extern "C" __attribute__((visibility("hidden"))) void good();

extern "C" void callee() { throw 7; }

int main() {
  try {
    good();
    return 10;  // An exception must cross the good frame.
  } catch (int value) {
    return value == 7 ? 0 : 11;
  }
}
