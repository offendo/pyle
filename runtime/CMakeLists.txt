cmake_minimum_required(VERSION 3.21)
project(pyle_lean_runtime LANGUAGES NONE)
if(NOT (CMAKE_SYSTEM_NAME MATCHES "^(Linux|Darwin)$" AND CMAKE_HOST_SYSTEM_PROCESSOR MATCHES "^(x86_64|amd64|AMD64|aarch64|arm64)$"))
  message(FATAL_ERROR "The patched runtime supports Linux and macOS on x86_64 and ARM64")
endif()

set(LEAN_VERSION "$ENV{LEAN_VERSION}")
string(REGEX REPLACE "^.*:" "" LEAN_VERSION "${LEAN_VERSION}")
string(REGEX REPLACE "^v" "" LEAN_VERSION "${LEAN_VERSION}")
if(LEAN_VERSION AND NOT LEAN_VERSION STREQUAL "4.34.0")
  message(FATAL_ERROR "Patches currently support Lean 4.34.0 only")
endif()
set(LEAN_VERSION "4.34.0")
set(LEAN_GITHASH "293d5d0c0c3f3dded4688b3ccd6a33939ac5102b")
set(PYLE_BUILD_JOBS "$ENV{PYLE_BUILD_JOBS}" CACHE STRING "Maximum parallel runtime compiles")
if(PYLE_BUILD_JOBS STREQUAL "")
  set(PYLE_BUILD_JOBS 8)
endif()
if(NOT PYLE_BUILD_JOBS MATCHES "^[1-9][0-9]*$")
  message(FATAL_ERROR "PYLE_BUILD_JOBS must be a positive integer")
endif()
option(PYLE_PATCH_TASKS "Enable the experimental completed-task patch" "$ENV{PYLE_PATCH_TASKS}")
set(PYLE_RUNTIME_OUTPUT_DIR "${CMAKE_CURRENT_BINARY_DIR}/runtime" CACHE PATH "Patched runtime output directory")
find_program(ELAN_EXECUTABLE elan)
if(ELAN_EXECUTABLE)
  execute_process(COMMAND "${CMAKE_COMMAND}" -E env "ELAN_TOOLCHAIN=leanprover/lean4:v${LEAN_VERSION}"
      "${ELAN_EXECUTABLE}" which lean OUTPUT_VARIABLE LEAN_EXECUTABLE
      OUTPUT_STRIP_TRAILING_WHITESPACE COMMAND_ERROR_IS_FATAL ANY)
else()
  # Release containers mount the official toolchain directly, without elan.
  find_program(LEAN_EXECUTABLE lean REQUIRED)
endif()
find_program(PATCH_EXECUTABLE patch REQUIRED)
find_program(MAKE_EXECUTABLE NAMES gmake make REQUIRED)
find_program(PERL_EXECUTABLE perl REQUIRED)
find_program(SH_EXECUTABLE sh REQUIRED)
execute_process(COMMAND "${LEAN_EXECUTABLE}" --githash OUTPUT_VARIABLE installed_githash
    OUTPUT_STRIP_TRAILING_WHITESPACE COMMAND_ERROR_IS_FATAL ANY)
if(NOT installed_githash STREQUAL LEAN_GITHASH)
  message(FATAL_ERROR "Expected the official Lean ${LEAN_VERSION} toolchain (${LEAN_GITHASH})")
endif()
execute_process(COMMAND "${LEAN_EXECUTABLE}" --print-prefix OUTPUT_VARIABLE LEAN_PREFIX
    OUTPUT_STRIP_TRAILING_WHITESPACE COMMAND_ERROR_IS_FATAL ANY)
set(LEANC "${LEAN_PREFIX}/bin/leanc")
find_program(AR_EXECUTABLE NAMES llvm-ar ar HINTS "${LEAN_PREFIX}/bin" REQUIRED)
execute_process(COMMAND "${LEANC}" --version OUTPUT_VARIABLE compiler_version COMMAND_ERROR_IS_FATAL ANY)
if(NOT compiler_version MATCHES "clang version 22\\.1\\.4")
  message(FATAL_ERROR "Expected the official Lean toolchain with Clang 22.1.4")
endif()

include(FetchContent)
if(POLICY CMP0135)
  cmake_policy(SET CMP0135 NEW)
endif()
file(READ "${CMAKE_CURRENT_SOURCE_DIR}/sources.json" manifest)
set(dependencies lean mimalloc libuv gmp openssl)
if(CMAKE_SYSTEM_NAME STREQUAL "Linux")
  list(APPEND dependencies libcxx)
endif()
foreach(name IN LISTS dependencies)
  string(JSON url GET "${manifest}" "${name}" url)
  string(JSON sha GET "${manifest}" "${name}" sha256)
  # Fetch sources only; do not add the dependencies' own CMake projects.
  FetchContent_Declare(${name} URL "${url}" URL_HASH "SHA256=${sha}"
    TLS_VERIFY ON SOURCE_SUBDIR pyle-source-only)
endforeach()
FetchContent_MakeAvailable(${dependencies})
# Linux releases bundle LLVM's libc++; macOS releases use the system libc++.
if(CMAKE_SYSTEM_NAME STREQUAL "Linux")
  set(libcxx_SOURCE_DIR "${libcxx_SOURCE_DIR}/libcxx")
  set(libcxx_headers "${CMAKE_CURRENT_BINARY_DIR}/headers/libcxx")
  set(SOURCE "${libcxx_SOURCE_DIR}")
  set(OUTPUT "${libcxx_headers}")
  include(configure-libcxx.cmake)
  set(cxx_headers "${libcxx_headers}" "${libcxx_SOURCE_DIR}/include")
  set(cxx_header_dependencies "${libcxx_headers}/__config_site" "${libcxx_headers}/__assertion_handler")
endif()

# Generate dependency headers in the build tree; downloaded sources stay pristine.
set(gmp_headers "${CMAKE_CURRENT_BINARY_DIR}/headers/gmp")
file(MAKE_DIRECTORY "${gmp_headers}")
# GMP 6.3's configure probes require pre-C23 function declarations.
set(gmp_cflags "$ENV{CFLAGS}")
if(gmp_cflags STREQUAL "")
  set(gmp_cflags "-O2")
endif()
add_custom_command(OUTPUT "${gmp_headers}/gmp.h"
  COMMAND "${CMAKE_COMMAND}" -E env "ABI=64" "CFLAGS=${gmp_cflags} -std=gnu17"
          "${SH_EXECUTABLE}" "${gmp_SOURCE_DIR}/configure" --disable-shared --disable-assembly
  WORKING_DIRECTORY "${gmp_headers}" DEPENDS "${gmp_SOURCE_DIR}/configure"
  COMMENT "Generating GMP headers (C17, 64-bit ABI)" VERBATIM)
set(openssl_headers "${CMAKE_CURRENT_BINARY_DIR}/headers/openssl")
file(MAKE_DIRECTORY "${openssl_headers}")
if(CMAKE_HOST_SYSTEM_PROCESSOR MATCHES "^(aarch64|arm64)$")
  set(openssl_target linux-aarch64)
  if(APPLE)
    set(openssl_target darwin64-arm64-cc)
  endif()
else()
  set(openssl_target linux-x86_64)
  if(APPLE)
    set(openssl_target darwin64-x86_64-cc)
  endif()
endif()
add_custom_command(OUTPUT "${openssl_headers}/generated.stamp"
  COMMAND "${PERL_EXECUTABLE}" "${openssl_SOURCE_DIR}/Configure" "${openssl_target}" no-shared no-tests
  COMMAND "${MAKE_EXECUTABLE}" "-j${PYLE_BUILD_JOBS}" build_generated
  COMMAND "${CMAKE_COMMAND}" -E touch "${openssl_headers}/generated.stamp"
  WORKING_DIRECTORY "${openssl_headers}" DEPENDS "${openssl_SOURCE_DIR}/Configure"
  COMMENT "Generating OpenSSL headers" VERBATIM)

# Patch private copies only. Reconfiguration starts from the original sources.
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
    "${CMAKE_CURRENT_SOURCE_DIR}/sources.json"
    "${CMAKE_CURRENT_SOURCE_DIR}/patches/lean-native-symbol-cache.patch"
    "${CMAKE_CURRENT_SOURCE_DIR}/patches/lean-completed-task.patch")
set(patch_source "${CMAKE_CURRENT_BINARY_DIR}/patch-source")
set(patch_work "${CMAKE_CURRENT_BINARY_DIR}/patch-work")
file(MAKE_DIRECTORY "${patch_work}/src/library" "${patch_work}/src/runtime")
file(MAKE_DIRECTORY "${patch_source}/src/library" "${patch_source}/src/runtime")
configure_file("${lean_SOURCE_DIR}/src/library/ir_interpreter.cpp" "${patch_work}/src/library/ir_interpreter.cpp" COPYONLY)
execute_process(COMMAND "${PATCH_EXECUTABLE}" -t -p1 -i "${CMAKE_CURRENT_SOURCE_DIR}/patches/lean-native-symbol-cache.patch"
  WORKING_DIRECTORY "${patch_work}" COMMAND_ERROR_IS_FATAL ANY)
if(PYLE_PATCH_TASKS)
  configure_file("${lean_SOURCE_DIR}/src/runtime/object.cpp" "${patch_work}/src/runtime/object.cpp" COPYONLY)
  execute_process(COMMAND "${PATCH_EXECUTABLE}" -t -p1 -i "${CMAKE_CURRENT_SOURCE_DIR}/patches/lean-completed-task.patch"
    WORKING_DIRECTORY "${patch_work}" COMMAND_ERROR_IS_FATAL ANY)
  configure_file("${patch_work}/src/runtime/object.cpp" "${patch_source}/src/runtime/object.cpp" COPYONLY)
  set(task_metadata ", \"completed-task\"")
endif()
configure_file("${patch_work}/src/library/ir_interpreter.cpp" "${patch_source}/src/library/ir_interpreter.cpp" COPYONLY)
file(CONFIGURE OUTPUT "${CMAKE_CURRENT_BINARY_DIR}/githash.h" CONTENT "#define LEAN_GITHASH \"@LEAN_GITHASH@\"\n" @ONLY)

# Match upstream: bundled LLVM/libc++ on Linux, Apple Clang/system libc++ on macOS.
set(runtime_cxx "${LEANC}")
set(flags -x c++ -std=c++20 -O3 -DNDEBUG -DLEAN_EXPORTING -DLEAN_MULTI_THREAD
    -DLEAN_USE_GMP -fPIC -ftls-model=initial-exec)
if(APPLE)
  find_program(APPLE_CXX_EXECUTABLE NAMES clang++ PATHS /usr/bin NO_DEFAULT_PATH REQUIRED)
  set(runtime_cxx "${APPLE_CXX_EXECUTABLE}")
  execute_process(COMMAND xcrun --show-sdk-path OUTPUT_VARIABLE sdk
      OUTPUT_STRIP_TRAILING_WHITESPACE COMMAND_ERROR_IS_FATAL ANY)
  set(deployment_target "${CMAKE_OSX_DEPLOYMENT_TARGET}")
  if(NOT deployment_target)
    set(deployment_target "$ENV{MACOSX_DEPLOYMENT_TARGET}")
  endif()
  if(NOT deployment_target)
    set(deployment_target "15.0")
  endif()
  list(APPEND flags -isysroot "${sdk}" "-mmacosx-version-min=${deployment_target}")
endif()
foreach(include_dir "${CMAKE_CURRENT_BINARY_DIR}" "${lean_SOURCE_DIR}/src"
    "${LEAN_PREFIX}/include" "${mimalloc_SOURCE_DIR}/include" ${cxx_headers}
    "${gmp_headers}" "${libuv_SOURCE_DIR}/include" "${openssl_headers}/include" "${openssl_SOURCE_DIR}/include")
  list(APPEND flags "-I${include_dir}")
endforeach()
if(CMAKE_SYSTEM_NAME STREQUAL "Linux")
  list(APPEND flags -isystem /usr/include)
  foreach(triple x86_64-linux-gnu aarch64-linux-gnu)
    if(EXISTS "/usr/include/${triple}")
      list(APPEND flags -isystem "/usr/include/${triple}")
    endif()
  endforeach()
endif()
execute_process(COMMAND "${AR_EXECUTABLE}" t "${LEAN_PREFIX}/lib/lean/libleanrt.a"
    OUTPUT_VARIABLE archive_members COMMAND_ERROR_IS_FATAL ANY)
string(REPLACE "\n" ";" archive_members "${archive_members}")
file(GLOB_RECURSE candidates "${lean_SOURCE_DIR}/src/runtime/*.cpp")
foreach(source IN LISTS candidates)
  get_filename_component(name "${source}" NAME)
  if("${name}.o" IN_LIST archive_members)
    if(PYLE_PATCH_TASKS AND name STREQUAL "object.cpp")
      list(APPEND sources "${patch_source}/src/runtime/object.cpp")
    else()
      list(APPEND sources "${source}")
    endif()
  endif()
endforeach()
list(APPEND sources "${mimalloc_SOURCE_DIR}/src/static.c" "${patch_source}/src/library/ir_interpreter.cpp")
file(MAKE_DIRECTORY "${CMAKE_CURRENT_BINARY_DIR}/objects" "${PYLE_RUNTIME_OUTPUT_DIR}")
set_property(GLOBAL PROPERTY JOB_POOLS "runtime_compile=${PYLE_BUILD_JOBS}")
foreach(source IN LISTS sources)
  get_filename_component(name "${source}" NAME)
  set(object "${CMAKE_CURRENT_BINARY_DIR}/objects/${name}.o")
  set(extra_flags "")
  if(name STREQUAL "static.c")
    set(extra_flags -DMI_SHARED_LIB -DMI_SHARED_LIB_EXPORT -DMI_WIN_NOREDIRECT -DMI_SECURE=0)
  endif()
  add_custom_command(OUTPUT "${object}"
    COMMAND "${runtime_cxx}" ${flags} ${extra_flags} -MMD -MF "${object}.d" -c "${source}" -o "${object}"
    DEPENDS "${source}" "${gmp_headers}/gmp.h" "${openssl_headers}/generated.stamp"
            "${CMAKE_CURRENT_BINARY_DIR}/githash.h" ${cxx_header_dependencies}
    DEPFILE "${object}.d" JOB_POOL runtime_compile COMMENT "Compiling ${name}" VERBATIM)
  if(name STREQUAL "ir_interpreter.cpp")
    set(interpreter_object "${object}")
  else()
    list(APPEND runtime_objects "${object}")
  endif()
endforeach()
set(cpp_archive "${CMAKE_CURRENT_BINARY_DIR}/libleancpp.a")
add_custom_command(OUTPUT "${cpp_archive}"
  COMMAND "${CMAKE_COMMAND}" -E copy "${LEAN_PREFIX}/lib/lean/libleancpp.a" "${cpp_archive}"
  COMMAND "${AR_EXECUTABLE}" r "${cpp_archive}" "${interpreter_object}"
  DEPENDS "${LEAN_PREFIX}/lib/lean/libleancpp.a" "${interpreter_object}"
  COMMENT "Replacing Lean's interpreter object" VERBATIM)
set(libraries "${LEAN_PREFIX}/lib/lean/libInit.a" "${LEAN_PREFIX}/lib/lean/libStd.a"
    "${LEAN_PREFIX}/lib/lean/libLean.a" "${cpp_archive}")
if(APPLE)
  set(runtime_name libleanshared.dylib)
  # leanc -shared adds -lLake_shared on macOS. This library is the Lean runtime
  # itself, so link it directly rather than pulling in Lake and stock Lean.
  set(runtime_linker "${APPLE_CXX_EXECUTABLE}")
  set(link_flags -dynamiclib -isysroot "${sdk}")
  foreach(library IN LISTS libraries)
    list(APPEND link_flags "-Wl,-force_load,${library}")
  endforeach()
  list(APPEND link_flags ${runtime_objects} "-mmacosx-version-min=${deployment_target}"
      "-Wl,-install_name,@rpath/${runtime_name}" -Wl,-headerpad_max_install_names -lc++)
  # Use the matching release's static dependencies; do not pick up Homebrew dylibs.
  foreach(dependency gmp uv ssl crypto)
    list(APPEND libraries "${LEAN_PREFIX}/lib/lib${dependency}.a")
    list(APPEND link_flags "${LEAN_PREFIX}/lib/lib${dependency}.a")
  endforeach()
else()
  set(runtime_name libleanshared.so)
  set(runtime_linker "${LEANC}")
  list(APPEND libraries "${LEAN_PREFIX}/lib/libc++.a" "${LEAN_PREFIX}/lib/libc++abi.a")
  set(link_flags -shared -Wl,--whole-archive ${libraries} ${runtime_objects} -Wl,--no-whole-archive
      "-Wl,-soname,${runtime_name}" -ldl -lm -lgmp -luv -lssl -lcrypto)
endif()
set(runtime_library "${PYLE_RUNTIME_OUTPUT_DIR}/${runtime_name}")
add_custom_command(OUTPUT "${runtime_library}"
  COMMAND "${runtime_linker}" -o "${runtime_library}" ${link_flags}
  DEPENDS ${libraries} ${runtime_objects} COMMENT "Linking patched Lean runtime" VERBATIM)
add_custom_target(patched_runtime ALL DEPENDS "${runtime_library}")
file(CONFIGURE OUTPUT "${PYLE_RUNTIME_OUTPUT_DIR}/runtime.json" CONTENT
  "{\n  \"lean_version\": \"@LEAN_VERSION@\",\n  \"lean_githash\": \"@LEAN_GITHASH@\",\n  \"patches\": [\"native-symbol-cache\"@task_metadata@]\n}\n" @ONLY)
install(FILES "${runtime_library}" "${PYLE_RUNTIME_OUTPUT_DIR}/runtime.json"
        DESTINATION _pyle_lean_runtime)
install(FILES "${LEAN_PREFIX}/LICENSE" "${LEAN_PREFIX}/LICENSES"
        DESTINATION _pyle_lean_runtime)
