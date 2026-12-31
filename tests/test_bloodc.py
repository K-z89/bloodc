import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from bloodc import BloodError, check, compile_to_c, compile_to_executable
from bloodc.lexer import tokenize
from bloodc.parser import parse


def run(source, test_mode=False):
    with tempfile.TemporaryDirectory() as tmp:
        exe = os.path.join(tmp, "program")
        compile_to_executable(source, exe, "test.blood", test_mode=test_mode)
        result = subprocess.run([exe], capture_output=True, text=True, timeout=10)
        return result


class LexerParserTests(unittest.TestCase):
    def test_numeric_suffixes(self):
        tokens = tokenize("let x = 60u64 + 1u8")
        suffixes = [t.suffix for t in tokens if t.kind == "int"]
        self.assertEqual(suffixes, ["u64", "u8"])

    def test_parse_function_with_effects(self):
        program = parse("""
            pub fn main() needs { std.sys.Fs } fails { std.sys.IoError } {
                println("hi")
            }
        """)
        self.assertEqual(program.decls[0].name, "main")

    def test_syntax_error_has_location(self):
        with self.assertRaises(BloodError) as ctx:
            parse("fn main( { }")
        self.assertIn("error:", str(ctx.exception))


class CompileRunTests(unittest.TestCase):
    def assert_output(self, source, expected):
        result = run(source)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, expected)

    def test_hello_and_string_concat(self):
        self.assert_output(
            'pub fn main() { println("Hello, " + "Blood!") }',
            "Hello, Blood!\n")

    def test_arithmetic_and_precedence(self):
        self.assert_output(
            "pub fn main() { println(2 + 3 * 4) println((2 + 3) * 4) }",
            "14\n20\n")

    def test_recursion_and_if_expression(self):
        self.assert_output("""
            fn fib(n: i64) -> i64 {
                if n < 2 { n } else { fib(n - 1) + fib(n - 2) }
            }
            pub fn main() { println(fib(15)) }
        """, "610\n")

    def test_while_break_continue(self):
        self.assert_output("""
            pub fn main() {
                let mut i = 0
                let mut total = 0
                while true {
                    i += 1
                    if i == 3 { continue }
                    if i > 5 { break }
                    total += i
                }
                println(total)
            }
        """, "12\n")

    def test_for_range_inclusive(self):
        self.assert_output("""
            pub fn main() {
                let mut total = 0
                for i in 1..=10 { total += i }
                println(total)
            }
        """, "55\n")

    def test_struct_and_mut_parameter(self):
        self.assert_output("""
            struct Counter { value: i64 }
            fn bump(mut c: Counter) { c.value += 1 }
            pub fn main() {
                let mut counter = Counter { value: 41 }
                bump(mut counter)
                println(counter.value)
            }
        """, "42\n")

    def test_enum_match_with_payload(self):
        self.assert_output("""
            enum Shape { Circle(f64), Square(f64), Point }
            fn area(s: Shape) -> f64 {
                match s {
                    .Circle(r) => 3.0 * r * r
                    .Square(side) => side * side
                    .Point => 0.0
                }
            }
            pub fn main() {
                println(area(.Square(4.0)))
                println(area(Shape.Point))
            }
        """, "16\n0\n")

    def test_match_literal_alternatives(self):
        self.assert_output("""
            fn kind(n: i64) -> str {
                match n {
                    1 | 2 | 3 => "small"
                    _ => "big"
                }
            }
            pub fn main() { println(kind(2)) println(kind(9)) }
        """, "small\nbig\n")

    def test_arrays_slices_and_iteration(self):
        self.assert_output("""
            fn sum(values: [i64]) -> i64 {
                let mut total: i64 = 0
                for v in values { total += v }
                total
            }
            pub fn main() {
                let xs = [1, 2, 3, 4, 5]
                println(sum(xs))
                println(sum(xs[1..4]))
                println(xs.len())
                println(xs[0])
            }
        """, "15\n9\n5\n1\n")

    def test_array_element_assignment(self):
        self.assert_output("""
            pub fn main() {
                let mut xs = [1, 2, 3]
                xs[1] = 20
                println(xs[1])
            }
        """, "20\n")

    def test_string_len_and_index(self):
        self.assert_output("""
            pub fn main() {
                let word = "blood"
                println(word.len())
                println(word[0])
            }
        """, "5\n98\n")

    def test_const_and_casts(self):
        self.assert_output("""
            const LIMIT: i64 = 100
            pub fn main() {
                let x: u64 = 7u64
                println(LIMIT + x.to_i64())
            }
        """, "107\n")

    def test_let_from_match(self):
        self.assert_output("""
            pub fn main() {
                let label: str = match 2 {
                    1 => "one"
                    2 => "two"
                    _ => "many"
                }
                println(label)
            }
        """, "two\n")

    def test_test_blocks(self):
        result = run("""
            fn double(n: i64) -> i64 { n * 2 }
            test "doubling" { assert double(21) == 42 }
        """, test_mode=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("1 test(s) passed", result.stdout)


class ErrorTests(unittest.TestCase):
    def assert_error(self, source, fragment):
        with self.assertRaises(BloodError) as ctx:
            compile_to_c(source, "test.blood")
        self.assertIn(fragment, str(ctx.exception))

    def test_undefined_name(self):
        self.assert_error("pub fn main() { println(nope) }", "undefined name")

    def test_immutable_assignment(self):
        self.assert_error(
            "pub fn main() { let x = 1 x = 2 }", "immutable")

    def test_type_mismatch(self):
        self.assert_error(
            'fn f() -> i64 { "text" } pub fn main() { println(f()) }',
            "type mismatch")

    def test_wrong_arity(self):
        self.assert_error(
            "fn f(a: i64) -> i64 { a } pub fn main() { println(f(1, 2)) }",
            "takes 1 argument")

    def test_refinement_rejects_literal(self):
        self.assert_error("""
            type Month = u8 where self >= 1 && self <= 12
            fn quarter(m: Month) -> str { "Q" }
            pub fn main() { println(quarter(13)) }
        """, "outside the range")

    def test_missing_main(self):
        self.assert_error("fn f() -> i64 { 1 }", "no 'main' function")

    def test_unknown_struct_field(self):
        self.assert_error("""
            struct P { x: i64 }
            pub fn main() { let p = P { x: 1, y: 2 } println(p.x) }
        """, "unknown field")


if __name__ == "__main__":
    unittest.main()


class V02Tests(unittest.TestCase):
    def test_generic_function_and_struct(self):
        out = run("""
            struct Box<T> { value: T }
            fn identity<T>(x: T) -> T { x }
            pub fn main() {
                let b = Box { value: 41 }
                println(b.value + 1)
                println(identity("blood"))
            }
        """).stdout
        self.assertEqual(out, "42\nblood\n")

    def test_impl_methods_and_generic_method(self):
        out = run("""
            struct Box<T> { value: T }
            impl Box {
                fn get(self) -> T { self.value }
                fn map<U>(self, f: fn(T) -> U) -> Box<U> {
                    Box { value: f(self.value) }
                }
            }
            pub fn main() {
                let b = Box { value: 20 }
                println(b.map(|x: i64| x + 22).get())
            }
        """).stdout
        self.assertEqual(out, "42\n")

    def test_option_and_result_with_try(self):
        out = run("""
            fn parse_positive(s: str) -> Result<i64, str> {
                let n = s.parse_i64()
                if n > 0 { .Ok(n) } else { .Err("bad") }
            }
            fn double_it(s: str) -> Result<i64, str> {
                let n = parse_positive(s)?
                .Ok(n * 2)
            }
            pub fn main() {
                match double_it("21") {
                    .Ok(n) => println(n)
                    .Err(e) => println(e)
                }
                match double_it("-1") {
                    .Ok(n) => println(n)
                    .Err(e) => println(e)
                }
            }
        """).stdout
        self.assertEqual(out, "42\nbad\n")

    def test_closures_and_higher_order_arrays(self):
        out = run("""
            pub fn main() {
                let xs = [1, 2, 3, 4]
                let ys = xs.map(|x: i64| x * 10)
                           .filter(|x: i64| x > 15)
                println(ys.fold(0, |acc: i64, x: i64| acc + x))
                let add = |a: i64, b: i64| a + b
                println(add(19, 23))
            }
        """).stdout
        self.assertEqual(out, "90\n42\n")

    def test_array_and_string_stdlib(self):
        out = run("""
            pub fn main() {
                let mut xs = [3, 1, 2]
                xs.push(0)
                xs.sort()
                println(xs[0])
                println(xs.pop())
                println(xs.contains(2))
                println("  Hello ".trim().upper())
                println("a,b,c".split(",").len())
                println("blood".starts_with("bl"))
            }
        """).stdout
        self.assertEqual(out, "0\n3\ntrue\nHELLO\n3\ntrue\n")

    def test_tuples(self):
        out = run("""
            fn divmod(a: i64, b: i64) -> (i64, i64) { (a / b, a % b) }
            pub fn main() {
                let pair = divmod(17, 5)
                println(pair.0)
                println(pair.1)
            }
        """).stdout
        self.assertEqual(out, "3\n2\n")

    def test_math_and_file_io(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "data.txt")
            out = run(f"""
                pub fn main() {{
                    println(sqrt(81.0))
                    println(write_file("{path}", "blood"))
                    println(read_file("{path}"))
                    println(max(3, 9))
                }}
            """).stdout
            self.assertEqual(out, "9\ntrue\nblood\n9\n")

    def test_imports(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "lib.blood"), "w") as fh:
                fh.write("pub fn square(n: i64) -> i64 { n * n }\n")
            main = os.path.join(tmp, "main.blood")
            source = 'import "lib.blood"\npub fn main() { println(square(6)) }\n'
            with open(main, "w") as fh:
                fh.write(source)
            exe = os.path.join(tmp, "prog")
            compile_to_executable(source, exe, filename=main)
            out = subprocess.run([exe], capture_output=True, text=True,
                                 check=True).stdout
            self.assertEqual(out, "36\n")

    def test_error_has_source_snippet(self):
        try:
            check("pub fn main() {\n    println(nope)\n}\n")
            self.fail("expected BloodError")
        except BloodError as exc:
            formatted = exc.format_with_source(
                "pub fn main() {\n    println(nope)\n}\n")
            self.assertIn("println(nope)", formatted)
            self.assertIn("^", formatted)


class V03Tests(unittest.TestCase):
    def test_capturing_closures(self):
        out = run("""
            pub fn main() {
                let factor = 10
                let scale = |x: i64| x * factor
                println(scale(4))
                let mut total = 0
                let add = |x: i64| { total += x }
                add(5)
                add(7)
                println(total)
                let xs = [1, 2, 3]
                println(xs.map(|x: i64| x + factor).sum())
            }
        """).stdout
        self.assertEqual(out, "40\n12\n36\n")

    def test_map(self):
        out = run("""
            pub fn main() {
                let mut scores: Map<str, i64> = Map.new()
                for name in ["kian", "sara", "kian"] {
                    scores.set(name, scores.get_or(name, 0) + 1)
                }
                println(scores.get_or("kian", 0))
                println(scores.len())
                println(scores.values().sum())
                println(scores.remove("sara"))
                println(scores.has("sara"))
            }
        """).stdout
        self.assertEqual(out, "2\n2\n3\ntrue\nfalse\n")

    def test_interpolation_and_destructuring(self):
        out = run("""
            pub fn main() {
                let name = "Kian"
                println("Salam {name}, {20 + 22}!")
                let (a, b) = (17 / 5, 17 % 5)
                println("{a} {b}")
            }
        """).stdout
        self.assertEqual(out, "Salam Kian, 42!\n3 2\n")

    def test_array_predicates(self):
        out = run("""
            pub fn main() {
                let xs = [1, 2, 3, 4]
                println(xs.any(|x: i64| x > 3))
                println(xs.all(|x: i64| x > 0))
                println(xs.count(|x: i64| x % 2 == 0))
                println(xs.sum())
            }
        """).stdout
        self.assertEqual(out, "true\ntrue\n2\n10\n")

    def test_wasm_target(self):
        import shutil
        if not shutil.which("clang") or not shutil.which("node"):
            self.skipTest("clang/node not available")
        with tempfile.TemporaryDirectory() as tmp:
            wasm = os.path.join(tmp, "program.wasm")
            compile_to_executable(
                'pub fn main() { println("wasm {6 * 7}") }',
                wasm, "test.blood", target="wasm")
            runner = os.path.join(os.path.dirname(__file__), "..",
                                  "tools", "run-wasm.mjs")
            result = subprocess.run(["node", runner, wasm],
                                    capture_output=True, text=True, timeout=10)
            self.assertEqual(result.stdout, "wasm 42\n")

    def test_formatter_and_ast(self):
        from bloodc.tools import ast_to_json, format_source
        formatted = format_source("pub fn main() {\nprintln(1)\n}\n")
        self.assertEqual(formatted, "pub fn main() {\n    println(1)\n}\n")
        self.assertIn('"FnDecl"', ast_to_json("pub fn main() { }"))


class V04Tests(unittest.TestCase):
    def assert_output(self, source, expected):
        result = run(source)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, expected)

    def test_match_guards_and_range_patterns(self):
        self.assert_output("""
            fn grade(s: i64) -> str {
                let g: str = match s {
                    90..=100 => "A",
                    80..90 => "B",
                    x if x >= 60 => "D",
                    _ => "F",
                }
                return g
            }
            pub fn main() {
                println(grade(95)) println(grade(80))
                println(grade(61)) println(grade(3))
            }
        """, "A\nB\nD\nF\n")

    def test_labeled_break_continue(self):
        self.assert_output("""
            pub fn main() {
                let mut total = 0
                'outer: for i in 0..5 {
                    for j in 0..5 {
                        if j == 2 { continue 'outer }
                        if i == 3 { break 'outer }
                        total += 1
                    }
                }
                println(total)
                let mut n = 0
                'rows: while n < 10 {
                    n += 1
                    if n == 3 { continue 'rows }
                    if n == 5 { break 'rows }
                }
                println(n)
            }
        """, "6\n5\n")

    def test_for_destructuring(self):
        self.assert_output("""
            pub fn main() {
                let pairs = [(1, "one"), (2, "two")]
                for (n, word) in pairs {
                    println(to_str(n) + "=" + word)
                }
            }
        """, "1=one\n2=two\n")

    def test_option_result_combinators(self):
        self.assert_output("""
            pub fn main() {
                let some: Option<i64> = .Some(21)
                let none: Option<i64> = .None
                println(some.map(|x: i64| -> i64 { x * 2 }).unwrap_or(0))
                println(none.unwrap_or(-1))
                println(some.is_some())
                println(none.is_none())
                let ok: Result<i64, str> = .Ok(7)
                println(ok.and_then(|x: i64| -> Result<i64, str> { .Ok(x + 1) }).unwrap())
                println(ok.is_ok())
            }
        """, "42\n-1\ntrue\ntrue\n8\ntrue\n")

    def test_string_and_array_methods(self):
        self.assert_output("""
            pub fn main() {
                println("ha".repeat(3))
                println("7".pad_left(3, "0"))
                println("7".pad_right(3, "."))
                println(["blood", "is", "fun"].join(" "))
                let nums = [5, 2, 8, 1, 9]
                println(nums.min()) println(nums.max())
                println(nums.first()) println(nums.last())
                println(nums.reversed().first())
                println(nums.take(2).sum())
                println(nums.drop(3).len())
                println("a\\nb".lines().len())
                println("hello".index_of("ll"))
            }
        """, "hahaha\n007\n7..\nblood is fun\n1\n9\n5\n9\n9\n7\n2\n2\n2\n")

    def test_stdlib_v04(self):
        self.assert_output("""
            pub fn main() {
                println(base64_encode("blood"))
                println(base64_decode("Ymxvb2Q="))
                println(json_escape("a\\"b"))
                println(path_basename("/home/kian/main.blood"))
                println(path_dirname("/home/kian/main.blood"))
                println(path_extension("/home/kian/main.blood"))
                println(gcd(48, 36))
                println(clamp(150, 0, 100))
                println(sign(-5))
                println(hash_str("blood") == hash_str("blood"))
            }
        """, 'Ymxvb2Q=\nblood\n"a\\"b"\nmain.blood\n/home/kian\nblood\n12\n100\n-1\ntrue\n')

    def test_did_you_mean(self):
        with self.assertRaises(BloodError) as ctx:
            run("pub fn main() { let count = 1 println(cuont) }")
        self.assertIn("did you mean 'count'", str(ctx.exception))

    def test_formatter_string_braces_and_repl_help(self):
        from bloodc.tools import format_source, repl
        formatted = format_source('pub fn main() {\nprintln("}")\nprintln(1)\n}\n')
        self.assertIn('    println(1)', formatted)
        inputs = iter([":help", ":clear", "exit"])
        out = []
        repl(input_fn=lambda prompt="": next(inputs),
             print_fn=lambda *a, **k: out.append(" ".join(str(x) for x in a)))
        self.assertTrue(any(":clear" in line for line in out))
