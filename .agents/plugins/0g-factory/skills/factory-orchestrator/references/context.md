# Worker context readiness

For each new task include `context` with the Gate 1 `specSha256`, `exclusions` (scope limits as strings), and four arrays named `contracts`, `terminology`, `decisions`, and `lessons`. Each entry names an existing repository-relative `path` using forward slashes and its lowercase raw-byte `sha256`. Include the applicable glossary, ADRs and verified lessons. Use empty arrays for inapplicable inputs. List assigned criteria in `acceptance_criteria`. Pass these references and exclusions to builders alongside their task. Legacy graphs can omit context.

In Standard, Dim and Dark, check inputs before dispatch and resume. Restore stale inputs or replan with fresh authority for changed scope. Never silently refresh hashes. A future wave's output belongs in dependencies until it exists.
