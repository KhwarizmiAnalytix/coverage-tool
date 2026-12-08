# SPDX-FileCopyrightText: Copyright (c) 2025-2026 XSigma
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0 OR LicenseRef-Commercial

"""Entry point for the html_report module when run as a script."""

from .cli import main

if __name__ == "__main__":
    exit(main())
