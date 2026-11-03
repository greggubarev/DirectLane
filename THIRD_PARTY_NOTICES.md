# Third-party notices

DirectLane uses [PyDivert 4.0.1](https://github.com/ffalcinelli/pydivert), a Python binding for WinDivert. PyDivert is available under LGPL-3.0-or-later or GPL-2.0-or-later; DirectLane uses the LGPL option. Its source is available in the linked repository. The license text is in [LICENSE-LGPL-3.0.txt](LICENSE-LGPL-3.0.txt).

PyDivert includes [WinDivert 2.2.2](https://github.com/basil00/WinDivert), consisting of a native library and a signed Windows driver. WinDivert is available under LGPL-3.0 or GPL-2.0; DirectLane uses the LGPL option. The portable build keeps the native files beside the application files; the single-file build extracts them to a temporary directory at runtime. The LGPL text is linked above.

DirectLane uses [psutil 7.1.3](https://github.com/giampaolo/psutil) to identify the executable that owns a connection. psutil is licensed under BSD-3-Clause; its license text is in [LICENSE-PSUTIL-BSD-3.txt](LICENSE-PSUTIL-BSD-3.txt).

DirectLane's own source is licensed under MIT. No code or executable from TrafikRuler is included.
