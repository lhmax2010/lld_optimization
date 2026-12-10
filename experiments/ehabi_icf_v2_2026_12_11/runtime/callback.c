__attribute__((noinline)) int invoke_callback(int (*callback)(void)) {
  return callback();
}
