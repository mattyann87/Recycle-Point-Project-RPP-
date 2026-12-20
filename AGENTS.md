# AGENTS.md

## Project
リサイクルポイント管理のDjango Webアプリ。

## Development rules
- Python 3.12とDjangoを使用する。
- ロジックは`recycle`アプリに実装し、設定は`config`に集約する。
- ユーザーごとのポイント残高と取引履歴はデータベースで管理する。
- ポイント変更はトランザクション内で行い、残高の二重計上を防ぐ。
- 変更後はマイグレーションの整合性とテストを実行する。
- 秘密情報をソースコードへ直接書かない。

## Commands
- `.venv/bin/python manage.py makemigrations`
- `.venv/bin/python manage.py migrate`
- `.venv/bin/python manage.py test`
- `.venv/bin/python manage.py runserver`
