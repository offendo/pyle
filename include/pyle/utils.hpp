#include <string>
#include <utility>

void trim_right(std::string &s);
void trim_left(std::string &s);
void trim(std::string &s);
std::pair<std::string, std::string> parse_header_and_body(const std::string &s);
void cleanup_lean_object(void *ptr);
