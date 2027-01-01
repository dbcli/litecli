# litecli

[![GitHub Actions](https://github.com/dbcli/litecli/actions/workflows/ci.yml/badge.svg)](https://github.com/dbcli/litecli/actions/workflows/ci.yml "GitHub Actions")

[Docs](https://litecli.com)

A command-line client for SQLite databases that has auto-completion and syntax highlighting.

![Completion](https://raw.githubusercontent.com/dbcli/litecli/refs/heads/main/screenshots/litecli.png)
![CompletionGif](https://raw.githubusercontent.com/dbcli/litecli/refs/heads/main/screenshots/litecli.gif)

## Installation

If you already know how to install python packages, then you can install it via pip:

You might need sudo on linux.

```
$ pip install -U litecli[sqlean]
```

For MacOS users, you can also use Homebrew to install it:

```
$ brew install litecli
```

## Usage

```
$ litecli --help

Usage: litecli [OPTIONS] [DATABASE]

Examples:
  - litecli sqlite_db_name
```

A config file is automatically created at `~/.config/litecli/config` at first launch. For Windows machines a config file is created at `~\AppData\Local\dbcli\litecli\config` at first launch. See the file itself for a description of all available options.

### Named parameters

Use `.parameter` (or `.param`) to reuse a value in queries, favorites and
files run with `.read` on the current connection. In a script, put each
parameter command on its own line or end it with a semicolon.

```sql
.parameter set :user_id 42
SELECT * FROM users WHERE id = :user_id;
.parameter list
.parameter unset :user_id
.parameter clear
```

LiteCLI binds values as data. Numbers and `NULL` keep their types. Quote text
such as `'0042'` or `'O''Brien'` to preserve it. Other input such as `2+2`
is text, so it won't be evaluated as SQL. The prefixes `:`, `@` and `$` refer
to the same name. Opening another database clears the bindings.

## Docs

Visit: [litecli.com/features](https://litecli.com/features)
