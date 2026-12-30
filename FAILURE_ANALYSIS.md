# Three limitations reproduced in local retrieval

Run each question in a new chat with All states selected.

## 1. “What was the population of Karnataka in 2001?”

The app says it has no complete 2001 count. The [growth narrative](sources/karnataka.md#L171) gives 5,28,50,562.

The count index is built from 2011 statements. The lookup does not turn historical counts embedded in prose into facts. A fix would add a narrative retrieval step on missing coverage and validate geography, period and unit before accepting a quoted answer. A regression test should also reject a 2021 request.

## 2. “Which district in Odisha had the highest share of agricultural labourers?”

The parser asks for a rural or urban population share. That clarification points to the wrong denominator.

The generic word “share” maps to residence share, and the catalog omits [Statement 34](sources/odisha.md#L5183), where the denominator is total workers. Check the requested denominator before asking for residence. Index the worker-category columns and validate each percentage against total workers before ranking.

## 3. “What was the median literacy rate across Odisha districts?”

The app refuses the aggregation although individual district rates are available.

The verified operation set has no median contract. A general-purpose model could propose a calculation, but the verifier could not check whether it excluded the state total or handled the two middle values. Add a median operation that verifies all 30 district codes, sorts the reported rates and independently checks the mean of positions 15 and 16. Label the result as an unweighted district median.
