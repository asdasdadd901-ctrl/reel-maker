#!/usr/bin/env bash
# تجربة سريعة من غير أي ملفات
set -e
cd "$(dirname "$0")"
python3 reel.py check
python3 reel.py demo --fast
echo "الفيديو في projects/demo/out/"
