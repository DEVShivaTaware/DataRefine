# Synchronization recovery

On launch the application opens with monitoring disabled. The workspace lease excludes a second publisher. The worker revalidates the committed generation against the database and files. It never promotes a pending directory by age or a database commit alone. If verification fails, the standard project view can remain visible. Check the generation label before relying on results.

| Condition | Action |
| --- | --- |
| Missing, unstable, unreadable or unsupported source | Close the writer, check the header, newline, encoding and permissions, replace the inbox copy and retry. |
| Pipeline locked | Allow the existing CLI or desktop operation to finish, then select Synchronize now. |
| Processing or verification failed | Read the fixed stage category in History. Check disk, Docker and the source. Previously published results remain selected. |
| Cancellation requested | Allow the active stage to reach a safe boundary. A completed pointer swap wins over a late request. Disabling only prevents future requests. |
| Pending after restart | Restore Docker access, check the displayed active generation and request synchronization explicitly. Unpublished work is discarded before recapture, even if its database commit succeeded. |
| Missing active service or damaged evidence | Restore the matching service and intact private workspace from a trusted backup. Restart and check the generation. Never edit checksums, pointers or keys to make verification pass. |
| Damaged journal, unexpected owner or repeated cleanup failure | Stop monitoring. Preserve the workspace for local inspection. Verify directory markers and exact Compose labels. Never prune shared storage. |

Tests interrupted journal replacement and injected candidate failures at capture, processing, database, analysis and validation boundaries. The native demo started with an incomplete pre-capture marker, processed a pending incompatible file after a successful generation, recovered an unchanged source, and cancelled real profiling. A separate restart reopened a verified generation. The isolated writer rolled back a test insertion and excluded a second advisory lock holder. Boundary simulations do not establish power-loss durability. Forced termination at every commit or cleanup instruction, concurrent malicious local filesystem mutation and automatic repair of lost Docker volumes remain unverified. A crash during cleanup can require manual ownership review.

## Generic tables in Phase 19

A generic pending generation never supersedes an active generation just because a database commit succeeded. Open or refresh reconciles pending and retired resources before proceeding. Failed initial attempts without a valid version can be archived and removed. For drift, restore the approved ordered header and source types or review a separate import. Preserve the private registry and matching database volume together. See [lifecycle](DATASET_LIBRARY.md).

## Phase 21 process interruption trials

In a disposable generic library, the test parent started a child for each boundary and required abrupt exit code 71. A fresh reader recovered the journal and checked file integrity and PostgreSQL readback. Eight interruptions retained the prior two rows. The points were partial capture, completed capture, entry into duplicate processing, partial load, before commit, after commit, report writing and immediately before replacing the active journal. Two interruptions retained the new three rows, immediately after publication and after the retired schema was dropped. The first harness used an incorrect call signature during loading. Only the corrected ten-case series in logs/qa21/crashB.txt counts.

These are user-process exits on a running host. They do not exercise power loss, disk controller failure or a forced PostgreSQL crash. Retail synchronization has its own state machine. Do not extend the generic crash result to every retail step. Unexpected contents, shared files and wrong ownership should stop disposal. Retain evidence and investigate before retrying. [Live timing and storage](PERFORMANCE_BENCHMARKS.md) describe the separate retail check.
