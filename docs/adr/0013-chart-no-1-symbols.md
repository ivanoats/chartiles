# 0013. Draw our own symbols after U.S. Chart No. 1

Date: 2027-01-01

## Status

Accepted

## Context

The feature map used one generic mark for each object class and one blue for all
water. The IHO's S-52 and S-101 define the symbols ships use, but S-52 may not be
reproduced without permission and the S-101 catalogue has no licence. Both assume
a vessel's safety contour. U.S. Chart No. 1 shows the same objects and is in the
public domain.

## Decision

Draw our own symbols in JavaScript, modeled on U.S. Chart No. 1. Adopt S-52 display
rules that don't need vessel settings. Add no IHO symbol files, no tile57 dependency
and no Zig. Keep the published tiles unchanged.

## Consequences

The map reads like a chart and the code stays MIT. We maintain the symbols and
can't claim S-52 conformance. Adding an object class means drawing its symbol.
See [chart symbols](../chart-symbols.md).
