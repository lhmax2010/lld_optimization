# G-5 target-scoped linker injection

**Spec-only is feasible from the published recipe.** The change would
affect generated Ninja edges between GYP generation and Ninja execution.
The source and GYP files can remain untouched.

The ARM common path in `webapi-plugins.spec:436–514` exports
`GYP_GENERATORS=ninja`, constructs the common-profile feature options,
runs the bundled GYP on `src/tizen-wrt.gyp`, then runs
`ninja -C out/Default`. The public build log records the same ordering
with `clang=1`, `extension_host_os=common`, and both unit-test options
off. Every shipped DSO has a distinct `SOLINK(module)` edge.
For example, `src/bluetooth/bluetooth.gyp:7–8` declares
`tizen_bluetooth` as a `loadable_module`.

`src/common/common.gypi:91–102` supplies hidden compiler visibility
and the existing RELRO and as-needed flags. The common library has
its own default-visibility override in `src/common/common.gyp:67`.
Leaf GYP settings and `pkg-config.gypi:10–13` provide target flags
and link inputs. Bundled
`tools/gyp/pylib/gyp/generator/ninja.py:858–967` writes per-target
`ldflags` and emits a link edge with a `lib` binding and companion
`.TOC` output. Lines 1543–1568 expand
`$ld -shared $ldflags -o $lib` in the Linux module rule. Linux `ld`
defaults to the target C++ driver, with `LD_target` / `LD` overrides
at lines 1379 and 1419.

A future spec can add a post-GYP, pre-Ninja step with this scope:

1. Parse the generated subninja files and match a single
   `solink_module` edge for every DSO in `leaf-targets.txt`, using the
   literal `lib` binding and declared output.
2. Materialize its existing target-scope `ldflags` verbatim as a
   link-edge binding and append
   `-Wl,--version-script=<absolute-map> -Wl,--undefined-version`.
   Also add the map as an implicit prerequisite for that edge.
   Preserve the master rule, all compilation settings and all other
   link edges.
3. Fail closed on an existing edge-local flag assignment, unknown
   rule, missing target or duplicate edge. Verify the generated command
   difference with `ninja -t commands` in the subsequent experiment,
   then audit actual execve on both arms.

A package-wide LDFLAGS change would affect protected DSOs. No Ninja
graph was generated or rewritten in this read-only preflight.
