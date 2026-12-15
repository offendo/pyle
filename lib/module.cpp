#include "pyle/module.hpp"
#include "pyle/cache.hpp"
#include "pyle/evaluate.hpp"
#include "pyle/lean.hpp"
#include "pyle/utils.hpp"
#include <iostream>
#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

namespace py = pybind11;

using namespace std::chrono;

namespace pyle {

namespace {
// Lean's allocator and runtime have thread-local state. Python callers need
// the same setup as native ThreadPool workers, once per calling thread.
struct CallingThread {
  bool initialized = false;
  bool owned = false;
  void ensure() {
    if (!initialized) {
      lean_initialize_thread();
      initialized = owned = true;
    }
  }
  ~CallingThread() { if (owned) lean_finalize_thread(); }
};
thread_local CallingThread calling_thread;
}

pybind11::capsule pack_lean_object(lean_object *obj) {
  lean_inc(obj); // Each capsule owns its own reference.
  return pybind11::capsule(obj, "lean_object", [](PyObject *capsule) {
    calling_thread.ensure();
    cleanup_lean_object(PyCapsule_GetPointer(capsule, "lean_object"));
  });
}

lean_object *unpack_lean_object(const pybind11::capsule &capsule) {
  lean_object *obj = static_cast<lean_object *>(
    PyCapsule_GetPointer(capsule.ptr(), "lean_object"));
  return obj;
}

std::shared_ptr<Cache> from_dict(pybind11::dict dict, size_t size) {
  std::shared_ptr<Cache> cache = make_cache(size);
  for (auto &pair : dict) {
    auto key = pair.first.cast<std::string>();
    lean_object *env = static_cast<lean_object *>(
      PyCapsule_GetPointer(pair.second.ptr(), "lean_object"));
    if (!env) throw py::error_already_set();
    cache->put(key, env);
  }
  return cache;
}

pybind11::dict to_dict(Cache *cache) {
  std::lock_guard<std::mutex> lock(cache->mutex);
  py::dict dict;
  for (auto &[header, env] : cache->cache) {
    py::capsule capsule = pack_lean_object(env.get());
    dict[py::cast(header)] = capsule;
  }
  return dict;
}

py::tuple py_evaluate_one(
  const std::string &lean_code,
  std::optional<py::dict> opt_cache,
  uint32_t timeout,
  uint32_t cache_size,
  bool return_info_tree,
  bool persist) {
  calling_thread.ensure();
  // Unwrap the cache
  std::shared_ptr<Cache> state_cache =
    opt_cache.has_value() ? from_dict(opt_cache.value(), cache_size)
                          : make_cache(cache_size);

  // Step 1. Get the environment
  auto [header, body] = parse_header_and_body(lean_code);
  std::shared_ptr<lean_object> env = state_cache->get(header);

  // Step 2. Run the lean code, and parse the output
  auto start = high_resolution_clock::now();
  // If we found the env, DON'T PASS IN THE HEADER
  // TODO make "with header" and "without header" computation separate functions
  std::string response;
  long duration;
  {
    py::gil_scoped_release release_gil;
    std::unique_ptr<lean_object, decltype(&lean_dec)> lean_response(
      evaluate_one(lean_code, env.get(), timeout, return_info_tree, persist), &lean_dec);
    duration = duration_cast<milliseconds>(high_resolution_clock::now() - start).count();
    auto [json, header_env, final_state] = parse_lean_output(lean_response.get());
    response = std::move(json);
    if (header_env) state_cache->put(header, header_env);
  }
  py::dict cache_dict = to_dict(state_cache.get());
  py::object decoded = py::module_::import("json").attr("loads")(response);
  return py::make_tuple(decoded, duration, cache_dict);
}

py::tuple py_evaluate_many(
  const std::vector<std::string> &lean_code,
  std::optional<py::dict> opt_cache,
  uint32_t timeout,
  uint32_t n_workers,
  uint32_t cache_size,
  bool return_info_tree) {
  calling_thread.ensure();

  // Unwrap the cache
  std::shared_ptr<Cache> state_cache =
    opt_cache.has_value() ? from_dict(opt_cache.value(), cache_size)
                          : make_cache(cache_size);
  std::vector<std::string> responses;
  std::vector<long> durations;
  Cache *new_cache_ptr;
  {
    py::gil_scoped_release release_gil;
    auto tuple =
      evaluate_many(lean_code, state_cache.get(), timeout, n_workers, return_info_tree);
    responses = std::get<0>(tuple);
    durations = std::get<1>(tuple);
    new_cache_ptr = std::get<2>(tuple);
  }

  py::dict dict = to_dict(new_cache_ptr);
  py::object loads = py::module_::import("json").attr("loads");
  py::list decoded;
  for (const auto &response : responses) decoded.append(loads(response));
  return py::make_tuple(decoded, durations, dict);
}

py::tuple py_parse_header_and_body(const std::string &s) {
  auto [header, body] = parse_header_and_body(s);
  return py::make_tuple(header, body);
}

void initialize(const std::string &lean_prefix) {
  static bool initialized = false;
  if (initialized) return;
  lean_initialize();
  calling_thread.initialized = true;
  // lean_initialize_runtime_module();
  uint8_t builtin = 1;
  lean_init_search_path(lean_io_mk_world());
  lean_object *res = initialize_pyle_Pyle_Frontend(builtin);
  if (lean_io_result_is_ok(res)) {
    lean_dec_ref(res);
  } else {
    lean_io_result_show_error(res);
    lean_dec(res);
    std::cerr << "Error: could not initialize Lean!" << std::endl;
    std::exit(1);
  }
  lean_init_task_manager();
  lean_io_mark_end_initialization();
  lean_object *path_result = pyle_init_search_path(lean_mk_string(lean_prefix.c_str()));
  if (!lean_io_result_is_ok(path_result)) {
    lean_io_result_show_error(path_result);
    lean_dec(path_result);
    throw std::runtime_error("Could not initialize Pyle module search paths");
  }
  lean_dec(path_result);
  initialized = true;
}

} // namespace pyle

PYBIND11_MODULE(_native, m) {
  m.attr("BACKEND_INTERFACE_VERSION") = 1;
  m.def("_initialize", &pyle::initialize);
  m.doc() = "Python interface for a Lean interpreter.";

  m.def(
    "evaluate",
    &pyle::py_evaluate_one,
    R"(Evaluates one Lean source string, releasing the GIL.
Returns (response_dict, duration_ms, cache). Timeout is in ms.
persist=True freezes newly imported environments until process exit to avoid
atomic reference-count traffic. It does not freeze an existing cache entry.)",
    py::arg("lean_code"),
    py::arg("state_cache") = py::none(),
    py::arg("timeout") = 0,
    py::arg("cache_size") = 5,
    py::arg("return_info_tree") = false,
    py::arg("persist") = false);

  m.def(
    "evaluate",
    &pyle::py_evaluate_many,
    R"(Evaluates a sequence of Lean source strings, releasing the GIL.
Returns (response_dicts, durations_ms, cache) in input order.
Uses n_workers threads. Timeout is in ms for each evaluation.)",
    py::arg("lean_code"),
    py::arg("state_cache") = py::none(),
    py::arg("timeout") = 0,
    py::arg("n_workers") = 1,
    py::arg("cache_size") = 5,
    py::arg("return_info_tree") = false);

  m.def(
    "parse_header_and_body",
    &pyle::py_parse_header_and_body,
    "Parse out header and body.",
    py::arg("lean_code"));
}
