# Feature spec for `env-config.local.yaml`

**Status** Implemented.

The shared config loader applies an optional `env-config.local.yaml` beside
the project's `env-config.yaml`. Projects can add the local file to
`.gitignore` to keep developer overrides out of version control.


## File discovery

- For a directory input, find the nearest `env-config.yaml` in that directory or
  its parents. If none exists, report the existing missing-config error.
- For a discovered or explicitly selected `env-config.yaml`, look for
  `env-config.local.yaml` only in the same directory. Any other explicitly
  selected YAML file loads on its own.
- Use the base config when the local file is missing, empty, or comment-only.
  Report the local path if the file is unreadable, contains invalid YAML, or
  has a non-mapping root.


## Merge rules

- Merge raw YAML values before interpolation.
- Merge mappings recursively, retaining base keys omitted from the local file
  and adding keys defined only in the local file.
- At a shared key, the local value replaces the base value unless both are
  mappings. A local list replaces the whole base list, so `[]` clears a group's
  membership.
