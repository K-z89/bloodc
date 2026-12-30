# 🤝 Contributing to bloodc

1. Python 3.10+ and a C compiler are all you need.
2. Run the tests: `python3 -m unittest discover -s tests -v`
3. Compile the examples: `python3 -m bloodc examples/hello.blood -o hello`
4. New language features should come with a test in `tests/test_bloodc.py`
   and, when user-facing, an example in `examples/`.
5. Keep diagnostics friendly: errors carry `file:line:column`, the source
   line, and a caret. 🩸
