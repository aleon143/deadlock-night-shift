**P2 — Ambiguous local files can silently pin the wrong logo**  
`tools/refresh_assets.py:389–392`

`--local-dir` selects the alphabetically first matching file without checking for duplicates. An outdated `alpha.jpg` alongside the intended `alpha.png` is imported successfully and credited to the PNG’s source URL.

**Evidence:** An offline reproduction with a 60×60 JPEG and a 400×200 PNG returned zero failures and recorded a 60×60 logo against the PNG URL. Removing the JPEG produced the expected 128×64 logo.

**Smallest fix:** Require exactly one matching regular file per team. Report ambiguous matches through the existing failure path, preserving the previous logo and manifest entry. Add an offline regression test covering duplicate matches.