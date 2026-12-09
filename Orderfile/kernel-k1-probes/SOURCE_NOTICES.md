# Source provenance

The original K1 module fixtures in `fixtures/module/` carry the GPL-2.0-only
SPDX identifier. The existing two-TU symbol patch is already applied in the
shipped fixtures, and the ordering lists come from the K1 module delivery.
The GPL text for the fixtures is in `fixtures/COPYING`.

The three Common files in `tools/vendored/` originate from the approved Common
delivery commit `4ee3dc4d320237a330da12f091de0fe1d152b5c4`. They match the
source bytes used by the tested compatibility candidate `4e854a8da6cd73df7a4479b69a3c6fd9ab183703`.
The stream hashing correction is from `e438eebf75fdd85d701cbf267f811c3bd6110c5d`.
`SHA256SUMS` records the shipped bytes. Vendoring does not assert possession
or validation of the original Common repository identity.

The remaining files contain the K1 probe runner, local artifact validation,
synthetic tests and execution instructions. No blanket license is declared for
the original utility files. Linux and LLVM source trees, SDK packages, real
configuration and experimental data are external to this delivery.
