// RUN: %clang -### --target=armv7l-unknown-linux-gnueabihf --rtlib=libgcc -fshared-libgcc-helpers %s 2>&1 | FileCheck --check-prefix=ON %s
// RUN: %clang -### --target=thumbv7l-unknown-linux-gnueabihf --rtlib=libgcc -fshared-libgcc-helpers %s 2>&1 | FileCheck --check-prefix=ON %s
// RUN: %clang -### --target=armv7l-unknown-linux-gnueabihf --rtlib=libgcc -fshared-libgcc-helpers -shared %s 2>&1 | FileCheck --check-prefix=ON %s
// ON: "--push-state" "--as-needed" "-lgcc_s" "--pop-state" "-lgcc"
// ON-NOT: "--push-state"

// RUN: %clang -### --target=armv7l-unknown-linux-gnueabihf --rtlib=libgcc -fshared-libgcc-helpers -lgcc %s 2>&1 | FileCheck --check-prefix=MANUAL %s
// RUN: %clang -### --target=armv7l-unknown-linux-gnueabihf --rtlib=libgcc -fshared-libgcc-helpers -Wl,-lgcc %s 2>&1 | FileCheck --check-prefix=MANUAL %s
// MANUAL: "-lgcc" {{.*}}"--push-state" "--as-needed" "-lgcc_s" "--pop-state" "-lgcc"
// MANUAL-NOT: "--push-state"


// RUN: %clang -### --target=armv7l-unknown-linux-gnueabihf --rtlib=libgcc %s 2>&1 | FileCheck --check-prefix=OFF --implicit-check-not="--push-state" %s
// RUN: %clang -### --target=armv7l-unknown-linux-gnueabihf --rtlib=libgcc -fshared-libgcc-helpers -fno-shared-libgcc-helpers %s 2>&1 | FileCheck --check-prefix=OFF --implicit-check-not="--push-state" %s
// OFF: "-lgcc"

// RUN: %clang -### --target=armv7l-unknown-linux-gnueabihf --rtlib=libgcc -fshared-libgcc-helpers -static %s 2>&1 | FileCheck --check-prefix=STATIC --implicit-check-not="--push-state" %s
// RUN: %clang -### --target=armv7l-unknown-linux-gnueabihf --rtlib=libgcc -fshared-libgcc-helpers -static-libgcc %s 2>&1 | FileCheck --check-prefix=STATIC --implicit-check-not="--push-state" %s
// RUN: %clang -### --target=armv7l-unknown-linux-gnueabihf --rtlib=libgcc -fshared-libgcc-helpers -static-pie %s 2>&1 | FileCheck --check-prefix=STATIC --implicit-check-not="--push-state" %s
// STATIC: "-lgcc"

// RUN: %clang -### --target=armv7l-unknown-linux-gnueabihf --rtlib=libgcc -fshared-libgcc-helpers -nostdlib %s 2>&1 | FileCheck --check-prefix=NOSTDLIB --implicit-check-not="--push-state" %s
// RUN: %clang -### --target=armv7l-unknown-linux-gnueabihf --rtlib=libgcc -fshared-libgcc-helpers -nodefaultlibs %s 2>&1 | FileCheck --check-prefix=NOSTDLIB --implicit-check-not="--push-state" %s
// NOSTDLIB: "-o" "a.out"

// RUN: %clang -### --target=armv7l-unknown-linux-gnueabihf --rtlib=compiler-rt -fshared-libgcc-helpers %s 2>&1 | FileCheck --check-prefix=COMPILERRT --implicit-check-not="--push-state" %s
// COMPILERRT: "-o" "a.out"

// RUN: %clang -### --target=x86_64-unknown-linux-gnu --rtlib=libgcc -fshared-libgcc-helpers %s 2>&1 | FileCheck --check-prefix=NONARM --implicit-check-not="--push-state" %s
// NONARM: "-lgcc"

int main(void) { return 0; }
