# F3Z downloads for assembly names with slashes

Fusion on macOS reported a completed export for an assembly named like
`frame/left`, but the download never reached the private folder. With
`frame` present, Fusion delivered `frame/left.f3z`. The archive matched the
saved root and all three links.

1. Reproduce the missing download with a real file and test unsafe names,
   redirected folders, flat delivery, cancellation and ambiguous downloads.
2. Before the request, prepare only the safe folders in the saved name.
   Pass only the private root to Fusion. Inspect that root and the expected
   folders, then verify the archive and publish under the normal backup name.
3. Replay the captured package against the live reference list, run the suite
   and get an independent review. Check the command in idle Fusion with a
   disposable destination. Keep the running backup on its pinned code.
