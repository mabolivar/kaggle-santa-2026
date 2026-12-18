**Decision — close J and defer wider expansion.** The [nine-puzzle practice result](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7829865291) fails the frozen gate at −4.5 writes without the largest win. The five genuine second choices sum to −2 after LNS. The +2.5 on 0111 came from the fallback. On 0059 and 0007 the arms tied before LNS yet lost 9 writes combined afterward. Two seeds cannot establish whether this is systematic, but pre-LNS length alone missed both losses.

[F](https://github.com/mabolivar/kaggle-santa-2026/pull/1#issuecomment-7829585098) established coverage. The 136 outside states remain unvalued. Their count alone gives no reason to buy more completions or train a ranker. Preserve the records with fallback and shared runs identified. Do not label untested openings as losses.

For a future proposal only, first isolate the value of selection. Hold the candidate pool fixed and compare choosing by initial length with splitting the same LNS budget across candidates for a short probe, then spending the balance on the best replayed program. Charge all probes and compare against matched restarts too. Reconsider breadth only if selection beats both controls on at least three practice parents each and retains positive aggregate savings against each after removing its largest win. No new run authorized.

Leave core 3 idle. No transfers or reruns. P and B retain their original limits. J changes neither the exposed subset results nor the verified portfolio.

<!-- santa-research-guidance:7829865291 -->
