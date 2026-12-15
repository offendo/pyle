cmake_minimum_required(VERSION 3.21)
project(pyle LANGUAGES C CXX)
set(CMAKE_EXPORT_COMPILE_COMMANDS 1)
# set(CMAKE_CXX_FLAGS_DEBUG  "-g -pg -Wall")
if(WIN32)
    message(FATAL_ERROR "Pyle source installs currently support Linux and macOS only")
endif()
find_package(Threads REQUIRED)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)
option(PYLE_PORTABLE_WHEEL "Bundle Lean libraries and standard modules" OFF)
if(PYLE_PORTABLE_WHEEL AND NOT ((CMAKE_SYSTEM_NAME STREQUAL "Linux" OR APPLE) AND CMAKE_SYSTEM_PROCESSOR MATCHES "^(x86_64|amd64|AMD64|aarch64|arm64)$"))
    message(FATAL_ERROR "Portable wheels support Linux and macOS on x86_64 and ARM64")
endif()
# Portable wheels explicitly load the selected stock/patched runtime in Python.
# On macOS this also avoids binding the extension to stock Lean via two-level
# dylib namespaces. Development Linux builds retain their normal link dependency.
set(PYLE_RUNTIME_LIBRARIES Init_shared leanshared_1 leanshared)
if(PYLE_PORTABLE_WHEEL OR APPLE)
    set(PYLE_RUNTIME_LIBRARIES "")
endif()
if(APPLE)
    set(rpt "@loader_path")
else()
    set(rpt "$ORIGIN")
endif()

# ––––––––––––––––––––––––––––––––––––––––––––––––––
# 1) find pybind11
# ––––––––––––––––––––––––––––––––––––––––––––––––––
set(PYBIND11_FINDPYTHON ON)
find_package(pybind11 CONFIG REQUIRED)

# ––––––––––––––––––––––––––––––––––––––––––––––––––
# 2) locate Lean sysroot
# ––––––––––––––––––––––––––––––––––––––––––––––––––
find_program(LEAN_EXECUTABLE lean REQUIRED)
find_program(LAKE_EXECUTABLE lake REQUIRED)
file(STRINGS "${CMAKE_SOURCE_DIR}/lean-toolchain" PYLE_TOOLCHAIN LIMIT_COUNT 1)
string(REGEX REPLACE ".*:v" "" PYLE_LEAN_VERSION "${PYLE_TOOLCHAIN}")
execute_process(
  COMMAND "${LEAN_EXECUTABLE}" --version
  WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
  OUTPUT_VARIABLE LEAN_VERSION_OUTPUT
  ERROR_VARIABLE LEAN_ERROR
  RESULT_VARIABLE LEAN_RESULT
)
string(REPLACE "." "\\." PYLE_LEAN_VERSION_PATTERN "${PYLE_LEAN_VERSION}")
if(NOT LEAN_RESULT EQUAL 0 OR NOT LEAN_VERSION_OUTPUT MATCHES "version ${PYLE_LEAN_VERSION_PATTERN}([, )]|$)")
  message(FATAL_ERROR "Pyle requires ${PYLE_TOOLCHAIN}. Install it with `elan toolchain install ${PYLE_TOOLCHAIN}`. ${LEAN_ERROR} Found: ${LEAN_VERSION_OUTPUT}")
endif()
execute_process(
  COMMAND "${LEAN_EXECUTABLE}" --print-prefix
  WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
  OUTPUT_VARIABLE LEAN_PREFIX
  OUTPUT_STRIP_TRAILING_WHITESPACE
  RESULT_VARIABLE LEAN_PREFIX_RESULT
)
if(NOT LEAN_PREFIX_RESULT EQUAL 0 OR NOT EXISTS "${LEAN_PREFIX}/include/lean/lean.h")
  message(FATAL_ERROR "Could not locate the installed Lean toolchain")
endif()
# Use lake from the validated toolchain, rather than another version on PATH.
set(LAKE_EXECUTABLE "${LEAN_PREFIX}/bin/lake")
set(LEAN_INCLUDE_DIR "${LEAN_PREFIX}/include")
set(LEAN_LIB_DIR     "${LEAN_PREFIX}/lib/lean")
set(PYLE_LEAN_RUNTIME_DIR "$ENV{PYLE_LEAN_RUNTIME_DIR}" CACHE PATH "Optional directory containing a compatible patched libleanshared")
if(PYLE_PORTABLE_WHEEL AND PYLE_LEAN_RUNTIME_DIR)
    message(FATAL_ERROR "Build portable Pyle with stock Lean; install the companion runtime wheel to enable patches")
endif()

# ––––––––––––––––––––––––––––––––––––––––––––––––––
# 3) run lake build now
# ––––––––––––––––––––––––––––––––––––––––––––––––––
execute_process(
  COMMAND "${LAKE_EXECUTABLE}" build
  WORKING_DIRECTORY ${CMAKE_SOURCE_DIR}
  RESULT_VARIABLE _lake_build_res
)
if (NOT _lake_build_res EQUAL 0)
    message(FATAL_ERROR "Failed to run `lake build`")
endif()
set(LAKE_LIB_DIR "${CMAKE_SOURCE_DIR}/.lake/build/lib")

# ––––––––––––––––––––––––––––––––––––––––––––––––––
# 4) import the Pyle static library
# ––––––––––––––––––––––––––––––––––––––––––––––––––
find_library(PYLELIB NAMES pyle_Pyle Pyle PATHS ${LAKE_LIB_DIR} NO_DEFAULT_PATH)
if (NOT PYLELIB)
    message(FATAL_ERROR "Could not find libPyle in ${LAKE_LIB_DIR}")
endif()
add_library(Pyle STATIC IMPORTED)
set_target_properties(Pyle PROPERTIES IMPORTED_LOCATION "${PYLELIB}")

# ––––––––––––––––––––––––––––––––––––––––––––––––––
# 5) import Lean’s runtime libraries
# ––––––––––––––––––––––––––––––––––––––––––––––––––
foreach(libname IN ITEMS Init_shared leanshared_1 leanshared)
    if(libname STREQUAL "leanshared" AND PYLE_LEAN_RUNTIME_DIR)
        set(${libname}_LIB "${PYLE_LEAN_RUNTIME_DIR}/libleanshared${CMAKE_SHARED_LIBRARY_SUFFIX}")
        if(NOT EXISTS "${${libname}_LIB}")
            message(FATAL_ERROR "Patched Lean runtime does not exist: ${${libname}_LIB}")
        endif()
    else()
        find_library(${libname}_LIB NAMES ${libname} PATHS ${LEAN_LIB_DIR} NO_DEFAULT_PATH)
    endif()
    if (NOT ${libname}_LIB)
        message(FATAL_ERROR "Could not find lib${libname} in ${LEAN_LIB_DIR}")
    endif()
    add_library(${libname} SHARED IMPORTED)
    set_target_properties(${libname} PROPERTIES IMPORTED_LOCATION "${${libname}_LIB}")
endforeach()


# ––––––––––––––––––––––––––––––––––––––––––––––––––
# 6) Pyle Lib
# ––––––––––––––––––––––––––––––––––––––––––––––––––
add_library(cpyle STATIC
    lib/evaluate.cpp
    lib/cache.cpp
    lib/utils.cpp
)
find_package(Python3 COMPONENTS Interpreter Development.Module REQUIRED)
target_include_directories(cpyle PRIVATE
    ${LEAN_INCLUDE_DIR}
    ${CMAKE_SOURCE_DIR}/include
)

target_link_libraries(cpyle PRIVATE
    Threads::Threads
    Pyle
    ${PYLE_RUNTIME_LIBRARIES}
)
set_target_properties(cpyle PROPERTIES
    CXX_STANDARD 17
    CMAKE_CXX_STANDARD_REQUIRED TRUE
    BUILD_RPATH "${rpt};${LEAN_LIB_DIR}"
    INSTALL_RPATH "${rpt};${LEAN_LIB_DIR}"
)

# –––––––––––––––––––––––
# 6) the Python extension
# –––––––––––––––––––––––
pybind11_add_module(pyle
    lib/module.cpp
)

target_include_directories(pyle PRIVATE
    ${LEAN_INCLUDE_DIR}
    ${CMAKE_SOURCE_DIR}/include
)

target_link_libraries(pyle PRIVATE
    # Lean bundles LLVM's unwinder. GCC's personality routine requires GCC's
    # unwinder to precede it in the dynamic loader scope (including in Conda).
    $<$<AND:$<PLATFORM_ID:Linux>,$<CXX_COMPILER_ID:GNU>>:-Wl,--no-as-needed>
    $<$<AND:$<PLATFORM_ID:Linux>,$<CXX_COMPILER_ID:GNU>>:gcc_s>
    $<$<AND:$<PLATFORM_ID:Linux>,$<CXX_COMPILER_ID:GNU>>:-Wl,--as-needed>
    cpyle
    Pyle
    ${PYLE_RUNTIME_LIBRARIES}
)
if(APPLE)
    # Lean symbols resolve from the library loaded before importing _native.
    target_link_options(pyle PRIVATE "-Wl,-undefined,dynamic_lookup" "-Wl,-no_fixup_chains")
endif()
if (DEFINED CMAKE_LIBRARY_OUTPUT_DIRECTORY)
    set_target_properties(pyle PROPERTIES
        LIBRARY_OUTPUT_DIRECTORY "${CMAKE_LIBRARY_OUTPUT_DIRECTORY}"
    )
endif()

# ––––––––––––––––––––––––––––––––––––––––––––––––––
# 7) RPATH so runtime can find the .so files
# ––––––––––––––––––––––––––––––––––––––––––––––––––


set_target_properties(pyle PROPERTIES
    CXX_STANDARD            17
    CMAKE_CXX_STANDARD_REQUIRED TRUE
    BUILD_WITH_INSTALL_RPATH ON
    BUILD_RPATH             "${rpt};${PYLE_LEAN_RUNTIME_DIR};${LEAN_LIB_DIR}"
    INSTALL_RPATH           "${rpt};${PYLE_LEAN_RUNTIME_DIR};${LEAN_LIB_DIR}"
)

# ––––––––––––––––––––––––––––––––––––––––––––––––––
# 8) Explicitly install
# ––––––––––––––––––––––––––––––––––––––––––––––––––
if(PYLE_LEAN_RUNTIME_DIR AND CMAKE_SYSTEM_NAME STREQUAL "Linux")
    # `lake env` prepends the stock Lean directory to LD_LIBRARY_PATH. An
    # explicitly selected compatible runtime must take precedence over that.
    target_link_options(pyle PRIVATE "-Wl,--disable-new-dtags")
endif()
set_target_properties(pyle PROPERTIES OUTPUT_NAME _native)
if(PYLE_PORTABLE_WHEEL)
    set_target_properties(pyle PROPERTIES
        INSTALL_RPATH "${rpt}/lean/lib/lean"
        BUILD_RPATH "${LEAN_LIB_DIR}"
        INSTALL_RPATH_USE_LINK_PATH FALSE)
    if(CMAKE_SYSTEM_NAME STREQUAL "Linux")
        target_link_options(pyle PRIVATE "-Wl,--disable-new-dtags")
    endif()
    install(DIRECTORY "${LEAN_LIB_DIR}/" DESTINATION pyle_backend/lean/lib/lean
        FILES_MATCHING PATTERN "*.olean*" PATTERN "*.ir" PATTERN "*.ir.sig"
        PATTERN "*.so*" PATTERN "*.dylib")
    if(APPLE)
        # Lean's dylibs refer to siblings via @rpath without a search path.
        # Use direct sibling references in the wheel copies. Their headers have
        # little spare space, so shorten the install ID before changing paths.
        install(CODE [[
            file(GLOB lean_dylibs "${CMAKE_INSTALL_PREFIX}/pyle_backend/lean/lib/lean/*.dylib")
            foreach(library IN LISTS lean_dylibs)
                execute_process(COMMAND /usr/bin/otool -L "${library}"
                    OUTPUT_VARIABLE dependency_info COMMAND_ERROR_IS_FATAL ANY)
                # Skip the filename and the dylib's own install ID. Empty Lean
                # stubs have no sibling dependencies and no room for an rpath.
                string(REPLACE "\n" ";" dependencies "${dependency_info}")
                list(REMOVE_AT dependencies 0 1)
                if(dependencies MATCHES "@rpath/")
                    execute_process(COMMAND /usr/bin/otool -l "${library}"
                        OUTPUT_VARIABLE load_commands COMMAND_ERROR_IS_FATAL ANY)
                    get_filename_component(library_id "${library}" NAME_WE)
                    string(REGEX REPLACE "_shared$" "" library_id "${library_id}")
                    set(repair_args -id "${library_id}")
                    string(REGEX MATCHALL "@rpath/[^ \t\n;]+" sibling_dependencies "${dependencies}")
                    foreach(dependency IN LISTS sibling_dependencies)
                        string(REPLACE "@rpath/" "@loader_path/" sibling "${dependency}")
                        list(APPEND repair_args -change "${dependency}" "${sibling}")
                    endforeach()
                    execute_process(COMMAND /usr/bin/install_name_tool ${repair_args} "${library}"
                        COMMAND_ERROR_IS_FATAL ANY)
                    if(load_commands MATCHES "cmd LC_CODE_SIGNATURE")
                        execute_process(COMMAND /usr/bin/codesign --force --sign - "${library}"
                            COMMAND_ERROR_IS_FATAL ANY)
                    endif()
                    message(STATUS "Fixed sibling-library references in ${library}")
                endif()
                message("${dependency_info}")
            endforeach()
        ]])
    endif()
    install(FILES "${LEAN_PREFIX}/LICENSE" "${LEAN_PREFIX}/LICENSES" DESTINATION pyle_backend/lean)
    set(PYLE_PYTHON_LEAN_PREFIX "None")
else()
    # JSON produces a correctly escaped Python string for filesystem paths.
    execute_process(COMMAND "${Python3_EXECUTABLE}" -c
        "import json,sys; print(json.dumps(sys.argv[1]))" "${LEAN_PREFIX}"
        OUTPUT_VARIABLE PYLE_PYTHON_LEAN_PREFIX OUTPUT_STRIP_TRAILING_WHITESPACE
        COMMAND_ERROR_IS_FATAL ANY)
endif()
set(PYLE_PYTHON_RUNTIME_DIR "None")
if(PYLE_LEAN_RUNTIME_DIR)
    execute_process(COMMAND "${Python3_EXECUTABLE}" -c
        "import json,sys; print(json.dumps(sys.argv[1]))" "${PYLE_LEAN_RUNTIME_DIR}"
        OUTPUT_VARIABLE PYLE_PYTHON_RUNTIME_DIR OUTPUT_STRIP_TRAILING_WHITESPACE
        COMMAND_ERROR_IS_FATAL ANY)
endif()
execute_process(COMMAND "${LEAN_EXECUTABLE}" --githash
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
    OUTPUT_VARIABLE PYLE_LEAN_GITHASH OUTPUT_STRIP_TRAILING_WHITESPACE
    COMMAND_ERROR_IS_FATAL ANY)
configure_file(pyle_backend/toolchain.py.in "${CMAKE_CURRENT_BINARY_DIR}/toolchain.py" @ONLY)
install(FILES "${CMAKE_CURRENT_BINARY_DIR}/toolchain.py" DESTINATION pyle_backend)
install(TARGETS pyle DESTINATION pyle_backend)
