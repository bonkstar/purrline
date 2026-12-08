# The renderer is Python 3 with the standard library only

The original status line was bash plus jq. The rewrite is Python 3 with no third-party packages, because layered config merging, validation, schema migration, emoji display width and hex-to-256 colour conversion are impractical in bash, and the bash version relied on bash 4.2+ features that break on macOS's bundled bash 3.2. Costs ~30 ms of start-up per refresh, which is acceptable at a one-second refresh.
