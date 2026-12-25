# What the literature says about learning a builder, and whether we follow it (24 Dec)

Question from the owner: how is this handled in the literature, and are we following the proper guidelines? Papers were read from arXiv, methods
sections only. STAGE is cited from its abstract (jmlr.org is blocked here).

## 1. Three families that fit our problem

Our pipeline is **build, then improve** (slow cooling), and the score is the length after improvement.

| Family | Papers | Learns from | Fits us because |
|---|---|---|---|
| Imitate, then correct own mistakes | DAgger (1011.0686), AggreVaTe (1406.5979), LOLS (1502.02206) | the states the learner itself reaches, with the cost of each option | what we did |
| Self-improvement: search improves the learner's solution, the learner copies the improved one, repeat | Expert Iteration (1705.08439), SLIM (2401.11849), SIL (2403.19561) | its own improved solutions | no good teacher is needed; cooling is the improver |
| Learn what the improver will make of a start | STAGE (Boyan & Moore, JMLR 2000), DeepACO (2309.14032) | the result **after** local search | targets the score we care about |

Expert Iteration calls DAgger the special case without improving the expert ("removing the expert improvement step from online ExIt reduces it to DAgger").

## 2. Guidelines, and what we did

| Guideline | Source | Us | Verdict |
|---|---|---|---|
| Visit states with the current learner, keep all earlier data | DAgger: teacher only in round 1 "often performs best in practice" | same | followed |
| Weigh mistakes by what they cost | AggreVaTe; Expert Iteration prefers cost-aware targets | cost gaps used as weights | followed |
| One random decision per run, to avoid correlated samples | AggreVaTe (uniform random time), Expert Iteration (one position per game) | several decisions per build | partly |
| With a weak teacher, finish the run with a mix of teacher and learner, not the teacher | LOLS, bad teacher, dependency parsing, learner's own states: 65.4 finishing with the teacher, 89.4 with the mix, 87.5 with the learner | finished with the learner for a fixed number of steps, then an estimate | followed, except for the cut-off |
| Many rounds | DAgger: 20 in its first experiment | 3, stopped by our own rule | short |
| Enough data | Gasse et al. (1906.01629): 100,000 decisions from 10,000 instances | about 16,000 decisions from 628 puzzles | **far below** |
| Raw structure instead of hand-made numbers | Gasse et al.: graph network on the raw problem chose the best option 57-71% of the time, ranking and tree models on hand-made features 31-68% | linear model on 26 numbers | **not followed** |
| Copy the best option (softmax) rather than learn the full order | Gasse et al. | compared; pairwise order was slightly better for us | tested |
| Train on the result after local search when local search follows | DeepACO trains on both raw and improved length, because improved results vary so little that they are an inefficient signal alone; STAGE predicts the local search result | trained on length **before** cooling | **not followed** |
| Improve the teacher every round | Expert Iteration, SIL, SLIM | labels never used cooled programs | **not followed** |
| Judge on data not used for choosing | "Sampling luck" (2608.13087): picking and scoring on the same samples showed gains of 2.2-2.6% that vanished on fresh samples, and more data did not fix it | separate test set, used once; but 8,969 is the best of 15 checks on validation | mostly followed |
| Compare with a strong non-learned method at equal time | 2406.03503: a simple rule matched trained networks, and both lost to a classical solver | final test at equal CPU against continued cooling | followed |
| Expect trouble on sizes not seen in training | Joshi et al. (2006.07054) | all length bands in training | followed |

**Closest problem in the literature.** CircuitBuilder (2603.17075) learns short arithmetic circuits for polynomials: imitation first, then reinforcement
learning with tree search. It works on small targets; nothing we found learns programs of 100-300 steps on integers up to 2^60.

## 3. What follows for us

The loop itself was sound. The three real departures are: **the wrong target** (length before cooling), **too little information** (26 numbers), and
**no use of the improved programs**. The first is the most important, because with a weak target neither a network nor more data can help. (Later the same day: the target is weak on shorter puzzles but not on long ones, see `RESULTS.md`, "Learning from cooled programs".)

Order of work, cheapest and most decisive first:
1. **Is there anything to learn?** Cool the same start several times. If different starts for one puzzle do not differ by more than cooling luck, no start predictor can help.
2. **Can it be predicted on unseen puzzles?** Compare the current numbers, a tree model and a small graph network on the same labels.
3. **Only then** put it in the builder and run rounds of build, cool, learn.

One warning from our own history: copying decisions from cooled programs made the old policy worse (+2.2%). That builder could not propose about half
of the harder steps in those programs; the new one covers 81-96%, so the result may not carry over, but it has to be tested and not assumed.
