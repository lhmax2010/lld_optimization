struct Base {
  virtual int value() const;
  virtual int extra() const;
};
extern "C" __attribute__((noinline)) int dispatch(const Base&);
