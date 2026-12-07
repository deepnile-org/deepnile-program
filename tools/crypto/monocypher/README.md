# Monocypher 4.0.3 (vendored)

- From the official release, https://monocypher.org/download/monocypher-4.0.3.tar.gz (940,390 bytes), downloaded on
  14 Nov 2026 with the founder's yes (decision 83: D3).
- The tarball's SHA-512 matched the one published beside it:
  `40904ada5c7ee4f7741733e38b69a30a4b0561cbffba5ffe7c2dce16136d540251ec0d9056ff606510d3b5b708fb8a40db7e0870d4a0b2dc17ba2bfb880f8965`
- src/monocypher.c and src/monocypher.h compared line by line with GitHub's tag 4.0.3
  (LoupVaillant/Monocypher): identical but for the first comment line (the release says "4.0.3", the tag "__git__").
- Only these two files and the licence are kept here (CC-0 or 2-clause BSD, the user's choice: LICENCE.md).
- Audited by Cure53 in 2020 (version 3.1.1; the findings answered in 3.1.2). Used for the link's handshake and the
  encryption of every packet (docs\link-security-spec.md). Never modified here: an update replaces both files, with
  the same checks.
