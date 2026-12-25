# Project concepts

## Search and optimization

For modeling a new problem or reviewing a pruning rule, start with the [Pulse search guide](docs/solutions/design-patterns/pulse-search.md).

### Label

A description of a partial solution at a vertex, including accumulated cost, resources and the history needed to decide which continuations are legal. Several incomparable labels can occupy the same vertex.

### Demand set

The distinct values that a prefix must provide for a chosen arithmetic suffix. An earlier step in reverse search can replace one demand with several operand demands. A demand need not be an original puzzle target.

### Helper

A value produced in addition to the outputs required by a particular subproblem. The same value can be a helper for one target and a required output in a joint problem. The helper budget depends on that boundary.

### Completion

An executable continuation from a specific label to a valid terminal state. When combined with its prefix and verified, it supplies a feasible solution. A failed completion attempt leaves open the possibility of other continuations.

### Virtual program

An arithmetic construction that can retain all produced values. Distinct definitions measure its mathematical work. A physical program must fit the available registers and may need extra writes to rebuild discarded values.

### Proof scope

The starting conditions, legal actions, budgets and objective for which a search result is certified. A local repair, a fixed list of candidate plans and an unrestricted puzzle have different scopes.
