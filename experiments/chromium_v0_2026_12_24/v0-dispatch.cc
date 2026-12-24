#include "v0-base.h"
extern "C" int dispatch(const Base& b) { return b.value() + b.extra(); }
