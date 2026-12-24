#include <streambuf>
struct Buffer final : std::basic_streambuf<char> {
  int_type underflow() override;
};
Buffer::int_type Buffer::underflow() { return traits_type::eof(); }
extern "C" std::streambuf* make_buffer() { static Buffer result; return &result; }
extern "C" __attribute__((noinline)) int dispatch_buffer(std::streambuf* b) {
  return b->sgetc();
}
