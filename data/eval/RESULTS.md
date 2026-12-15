# Eval results (AI-checked)

Labelled by Claude (two blind labellers and an adjudicator), not by a human. Match rule and strata: README.md. TP = matched, FP = found but not in gold, FN = in gold but not found.

The labeller rows show agreement with the adjudicated gold, which was built from their union, so they are not an independent measure; they are there to show how far two careful readers differ.

## first reading (flagged)

| Stratum | § | Gold issues | Found | TP | FP | FN | Precision | Recall |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| all | 100 | 36 | 24 | 22 | 2 | 14 | 92 % | 61 % |
| random | 50 | 3 | 3 | 1 | 2 | 2 | 33 % | 33 % |
| outdated | 25 | 23 | 18 | 18 | 0 | 5 | 100 % | 78 % |
| deadline | 15 | 6 | 2 | 2 | 0 | 4 | 100 % | 33 % |
| dense | 10 | 4 | 1 | 1 | 0 | 3 | 100 % | 25 % |

Precision by family (right of reported): logic 0 of 1, outdated 19 of 19, outdated: deadlines 2 of 2, reference 1 of 1, wording 0 of 1.
Recall by family (a found issue may cover several gold issues here): logic 0 of 3, outdated names 23 of 24, outdated: deadlines 2 of 5, reference 1 of 1, wording 0 of 3.
Recall if one found issue may cover several gold issues in the same words (counted after the strict rule, for the county lists): 26 of 36 (72 %).

By §: 20 § flagged, 28 § with a gold issue, 18 in both (precision 90 %, recall 64 %).

## after second reading (confirmed)

| Stratum | § | Gold issues | Found | TP | FP | FN | Precision | Recall |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| all | 100 | 36 | 22 | 21 | 1 | 15 | 95 % | 58 % |
| random | 50 | 3 | 2 | 1 | 1 | 2 | 50 % | 33 % |
| outdated | 25 | 23 | 18 | 18 | 0 | 5 | 100 % | 78 % |
| deadline | 15 | 6 | 1 | 1 | 0 | 5 | 100 % | 17 % |
| dense | 10 | 4 | 1 | 1 | 0 | 3 | 100 % | 25 % |

Precision by family (right of reported): outdated 19 of 19, outdated: deadlines 1 of 1, reference 1 of 1, wording 0 of 1.
Recall by family (a found issue may cover several gold issues here): logic 0 of 3, outdated names 23 of 24, outdated: deadlines 1 of 5, reference 1 of 1, wording 0 of 3.
Recall if one found issue may cover several gold issues in the same words (counted after the strict rule, for the county lists): 25 of 36 (69 %).

By §: 18 § flagged, 28 § with a gold issue, 17 in both (precision 94 %, recall 61 %).

## labeller A

| Stratum | § | Gold issues | Found | TP | FP | FN | Precision | Recall |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| all | 100 | 36 | 42 | 36 | 6 | 0 | 86 % | 100 % |
| random | 50 | 3 | 4 | 3 | 1 | 0 | 75 % | 100 % |
| outdated | 25 | 23 | 24 | 23 | 1 | 0 | 96 % | 100 % |
| deadline | 15 | 6 | 9 | 6 | 3 | 0 | 67 % | 100 % |
| dense | 10 | 4 | 5 | 4 | 1 | 0 | 80 % | 100 % |

Precision by family (right of reported): logic 3 of 4, outdated 24 of 24, outdated: deadlines 5 of 8, reference 1 of 2, wording 3 of 4.
Recall by family (a found issue may cover several gold issues here): logic 3 of 3, outdated names 24 of 24, outdated: deadlines 5 of 5, reference 1 of 1, wording 3 of 3.
Recall if one found issue may cover several gold issues in the same words (counted after the strict rule, for the county lists): 36 of 36 (100 %).

By §: 30 § flagged, 28 § with a gold issue, 28 in both (precision 93 %, recall 100 %).

## labeller B

| Stratum | § | Gold issues | Found | TP | FP | FN | Precision | Recall |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| all | 100 | 36 | 37 | 34 | 3 | 2 | 92 % | 94 % |
| random | 50 | 3 | 3 | 2 | 1 | 1 | 67 % | 67 % |
| outdated | 25 | 23 | 24 | 23 | 1 | 0 | 96 % | 100 % |
| deadline | 15 | 6 | 5 | 5 | 0 | 1 | 100 % | 83 % |
| dense | 10 | 4 | 5 | 4 | 1 | 0 | 80 % | 100 % |

Precision by family (right of reported): logic 2 of 4, outdated 24 of 24, outdated: deadlines 4 of 4, reference 1 of 2, wording 3 of 3.
Recall by family (a found issue may cover several gold issues here): logic 2 of 3, outdated names 24 of 24, outdated: deadlines 4 of 5, reference 1 of 1, wording 3 of 3.
Recall if one found issue may cover several gold issues in the same words (counted after the strict rule, for the county lists): 34 of 36 (94 %).

By §: 28 § flagged, 28 § with a gold issue, 27 in both (precision 96 %, recall 96 %).
