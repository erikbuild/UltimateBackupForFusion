# recover from rate limits during Fusion scans

Two hub scans encountered 16 HTTP 429 responses to folder content reads. Fusion reported ten file listing errors and six subfolder listing errors through its Python API. One missed listing excluded 83 files even though the following subfolder request succeeded.

1. Reproduce both saved error signatures in tests. Cover explicit throttling, successful and empty responses, permanent errors, cancellation and exhausted retries.
2. Retry only the failed read before processing any entries. Request a fresh collection each time. Wait 5, 15 and 45 seconds with visible progress and cancellation. Honor a longer numeric retry delay when available. Keep a persistent error in the inventory and results.
3. Apply this to the shared scanner for hub, project and folder backups, including changed-only runs. Leave the command picker, pinned Resume inventories, cloud export jobs and disk formats alone. Healthy scans incur no extra waits. Document the behavior and record the evidence.
4. Run offline tests, check the real Fusion scanner against the verified hub inventory and exercise cancellation and recovery without deliberately overloading Autodesk. Verify the installed add-in, open tabs and startup setting. Obtain independent review, run the push gates and merge.

## review checks

1. Test both folder reads through the scanner, a real wait reaching its deadline, and explicit rate responses. Distinguish access errors containing file counts from HTTP status codes.
2. Share five minutes of retry waits across all projects. If a pause would exceed that allowance or Fusion asks for more than two minutes, stop listing and report an incomplete scan. Keep everything already enumerated.
3. Show the attempt count and next step on exhaustion. Replay saved errors separately from live reads and repeat the installed check after the changes.
