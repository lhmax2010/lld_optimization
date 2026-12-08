#include "re2/re2.h"
#include <cstdio>
#include <string>

int main() {
  const RE2 pattern("([A-Za-z]+)([0-9]+)");
  if (!pattern.ok()) return 2;
  unsigned matches = 0;
  for (unsigned i = 0; i < 1000; ++i) {
    std::string word, number;
    if (RE2::FullMatch("item12345", pattern, &word, &number) &&
        word == "item" && number == "12345") ++matches;
  }
  std::printf("matches=%u\n", matches);
  return matches == 1000 ? 0 : 3;
}
