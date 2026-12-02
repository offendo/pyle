cmake_minimum_required(VERSION 3.21)
project(pyle_lean_runtime LANGUAGES NONE)
if(NOT CMAKE_SYSTEM_NAME STREQUAL "Linux" OR NOT CMAKE_HOST_SYSTEM_PROCESSOR MATCHES "^(x86_64|amd64|AMD64)$")
  message(FATAL_ERROR "Pyle's patched extra currently supports x86_64 Linux only")
endif()
find_package(Python COMPONENTS Interpreter REQUIRED)
find_program(BASH_EXECUTABLE bash REQUIRED)
# Provisioning and compilation happen at wheel-build time, never at import time.
set(runtime_dir "${CMAKE_CURRENT_BINARY_DIR}/runtime")
execute_process(
  COMMAND "${CMAKE_COMMAND}" -E env "PYTHON=${Python_EXECUTABLE}"
          "PYLE_LEAN_RUNTIME_DIR=${runtime_dir}"
          "${BASH_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/patch-lean.sh"
  RESULT_VARIABLE patch_result
)
if(NOT patch_result EQUAL 0)
  message(FATAL_ERROR "Failed to build the patched Lean runtime; see output above")
endif()
install(FILES "${runtime_dir}/libleanshared.so" "${runtime_dir}/runtime.json"
        DESTINATION _pyle_lean_runtime)
