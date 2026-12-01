name: Daily Stock Price Update

on:
  schedule:
    - cron: "30 22 * * 1-5" # 台灣時間週二至週六早上 06:30（美股收盤後）
  workflow_dispatch:        # 允許隨時手動點按鈕測試更新

permissions:
  contents: write

jobs:
  update:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - run: pip install yfinance
      - run: python update_prices.py
      - name: Commit updated index.html
        run: |
          git config user.name "github-actions[bot]"
          git config user.email "github-actions[bot]@users.noreply.github.com"
          git add index.html
          git diff --staged --quiet || git commit -m "chore: daily stock prices update"
          git push
