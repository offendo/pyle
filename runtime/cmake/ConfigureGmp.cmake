cmake_minimum_required(VERSION 3.21)
find_program(SH_EXECUTABLE sh REQUIRED)
file(MAKE_DIRECTORY "${BINARY}")
# GCC 15 defaults to C23, but GMP 6.3's probes require old-style declarations.
set(flags "$ENV{CFLAGS}")
if(flags STREQUAL "")
  set(flags "-O2")
endif()
execute_process(
  COMMAND "${CMAKE_COMMAND}" -E env "ABI=64" "CFLAGS=${flags} -std=gnu17"
          "${SH_EXECUTABLE}" "${SOURCE}/configure" --disable-shared --disable-assembly
  WORKING_DIRECTORY "${BINARY}" RESULT_VARIABLE result
)
if(NOT result EQUAL 0)
  if(EXISTS "${BINARY}/config.log")
    file(STRINGS "${BINARY}/config.log" lines)
    foreach(line IN LISTS lines)
      if(line MATCHES "## Cache variables")
        break()
      endif()
      if(line MATCHES "error:|undefined reference|cannot find|not found")
        message("${line}")
      endif()
    endforeach()
  endif()
  message(FATAL_ERROR "GMP header configuration failed; see compiler diagnostics above")
endif()
