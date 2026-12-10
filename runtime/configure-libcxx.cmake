# ABI settings for the official Lean 4.34.0 Linux toolchains' bundled libc++.
set(_LIBCPP_ABI_VERSION 1)
set(_LIBCPP_ABI_NAMESPACE __1)
foreach(feature HAS_THREADS HAS_MONOTONIC_CLOCK HAS_TERMINAL HAS_THREAD_API_PTHREAD
                HAS_FILESYSTEM HAS_RANDOM_DEVICE HAS_LOCALIZATION HAS_UNICODE
                HAS_WIDE_CHARACTERS HAS_TIME_ZONE_DATABASE PSTL_BACKEND_SERIAL)
  set(_LIBCPP_${feature} 1)
endforeach()
set(_LIBCPP_HARDENING_MODE_DEFAULT _LIBCPP_HARDENING_MODE_NONE)
set(_LIBCPP_ASSERTION_SEMANTIC_DEFAULT _LIBCPP_ASSERTION_SEMANTIC_IGNORE)
configure_file("${SOURCE}/include/__config_site.in" "${OUTPUT}/__config_site" @ONLY)
configure_file("${SOURCE}/vendor/llvm/default_assertion_handler.in" "${OUTPUT}/__assertion_handler" COPYONLY)
