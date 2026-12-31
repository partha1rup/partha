# Partha Language Guide

Partha files use the `.partha` extension. A file may start with a language
line:

```partha
bhasha hinglish
```

or:

```partha
language english
```

English, Roman Hindi, and Hinglish keywords can be mixed because they map to
the same compiler instructions.

## Values and types

| Partha type | Meaning | LLVM type |
|---|---|---|
| `int` | 64-bit signed integer | `i64` |
| `float` | 64-bit floating point | `double` |
| `bool` | `true`/`sach` or `false`/`jhooth` | `i1` |
| `string` | UTF-8 text | `ptr` |
| `list[T]` | homogeneous list | `{ ptr, i64 }` |
| struct name | user-defined record | `%struct.Name` |
| `void` | no return value | `void` |

Variables are statically typed. Types are inferred when possible:

```partha
name = "Partha"
age: int = 25
const limit = 100
```

Easy Mode forms:

```partha
naam ko "Partha" yaad rakho
yaad rakho youtube link hai https://youtube.com/@parthadigitalskill
remember city as "Guwahati"
```

String interpolation uses braces:

```partha
bolo "Hello {naam}"
```

## Printing and display

```partha
bolo Hello doston
bolo "Hello" aur naam
dikhao "Welcome"
say "Hello"
show "Welcome"
print(42)
```

`bolo`, `likho`, `say`, and `print` write to the console. `dikhao` and `show`
display text; on the web target they become page text.

## Input

```partha
naam puchho "Tumhara naam kya hai?"
umar number puchho "Tumhari umar kya hai?"
ask city "Which city?"
ask score as int "Score: "
```

## Conditions

```partha
agar umar 18 ya zyada hai
    bolo "adult"
nahi to agar umar 13 ya zyada hai
    bolo "teen"
nahi to
    bolo "child"
```

Core form:

```partha
if score >= 90:
    print("A")
elif score >= 75:
    print("B")
else:
    print("Keep practicing")
```

Conditions must be `bool`. Logic uses `and`/`aur`, `or`/`ya`, and
`not`/`nahi`, with short-circuit evaluation. When one side of `aur` is text,
it joins text instead:

```partha
bolo "Hello " aur naam
```

## Loops

```partha
5 baar dohrao
    bolo "practice"

repeat 3 times
    say "learn"

for number in 1 to 5:
    print(number)

count = 0
while count < 3:
    print(count)
    count += 1
```

Ranges are inclusive. `break`/`roko` exits a loop and
`continue`/`aage badho` moves to the next iteration.

## Lists

```partha
skills mein ye rakho
    "Video Editing"
    "Canva"
    "AI Tools"

har skill ke liye
    bolo skill

bolo skills[0]
bolo len(skills)
bolo skills
```

Core form:

```partha
numbers: list[int] = [10, 20, 30]
print(numbers[1])
```

List indexes are bounds-checked at runtime.

## Functions

```partha
fn add(a: int, b: int) -> int:
    return a + b

fn greet(name: string):
    print("Hello " + name)

print(add(20, 22))
greet("Partha")
```

A program may use top-level statements or define `fn main()`. Functions can be
recursive. Non-void functions must return a value on every path.

Built-in functions:

- `len(string_or_list) -> int`
- `str(value) -> string`
- `int(value) -> int`
- `float(value) -> float`
- `abs(number) -> number`
- `min(a, b)`, `max(a, b)`
- `print(value)`, `show(value)`
- `input(prompt?) -> string`

## Structs

```partha
struct User:
    name: string
    age: int = 18
    active: bool = true

user = User("Partha")
user.age = 25
print(user)
print(user.name)
```

Struct fields are statically checked. Defaults may be omitted from the end of
a constructor call.

## C interoperability

```partha
extern "C" fn puts(text: string) -> int

puts("Hello from C")
```

Variadic C functions are supported:

```partha
extern "C" fn printf(format: string, ...) -> int

printf("Score: %lld\n", 42)
```

Extern functions are available on native targets. WebAssembly imports use the
Partha host runtime symbols instead.

## Web pages, links, and buttons

```partha
page banao "Partha Digital Skill"
count ko 0 rakho

badi heading dikhao "Count" aur count
text dikhao "Digital skills seekho asaan bhasha mein"

link banao "Mera YouTube Channel"
    jaye https://youtube.com/@parthadigitalskill
    naye tab mein khule

button banao "Ek Badhao"
    click par count mein 1 jodo

section banao "Choose Your Package"
card banao "Marketing Package" "Rs 999" "Start with core marketing skills."
card banao "Branding Package" "Rs 2,499" "Build your personal brand."
```

Build with:

```bash
partha build app.partha --target web -o dist
```

Only `https://`, `http://`, `mailto:`, and `tel:` links are accepted. Text is
escaped in generated HTML, and new-tab links receive
`rel="noopener noreferrer"`.

## Operators

- Arithmetic: `+`, `-`, `*`, `/`, `%`
- Word arithmetic: `plus`, `minus`, `guna`, `bhaag`
- Comparison: `==`, `!=`, `<`, `>`, `<=`, `>=`
- Logic: `and`/`aur`, `or`/`ya`, `not`/`nahi`
- Assignment: `=`, `+=`, `-=`, `*=`, `/=`, `%=`

Integer division with `/` produces a `float`, so `5 / 2` is `2.5`.
`%` requires integers. Division and remainder by zero produce a runtime error
instead of undefined behavior.

## Safety rules

Partha 1.0 has no null values, raw pointers, unsafe blocks, shell commands, or
implicit unsafe conversions. Type errors, undefined names, constant mutation,
unsafe links, wrong argument counts, and missing returns are compile-time
errors with file, line, column, source excerpt, and a hint where useful.

## Forms that send to WhatsApp

```partha
page banao "Digital Platform Selection Form"
analytics lagao "G-EXAMPLE"
badge dikhao "60-second form"
badi heading dikhao "Digital Platform Selection Form"
bold text dikhao "Let's Find Out If this Platform Is Right for you"
privacy text dikhao "Your details are not stored on this page."

form banao "Your details"
    whatsapp par bhejo "916001433476"
    message ki pehli line "Hello, I have filled the form."
    message ki aakhri line "Next"

    field banao "Your Full Name"
        type text
        placeholder "Enter your full name"
        kam se kam 3 akshar
        message mein naam "Full Name"
        galti par bolo "Please enter your full name."
        zaroori hai

    choice banao "Gender"
        option "Male"
        option "Female"
        galti par bolo "Please select your gender."
        zaroori hai

    submit button banao "Submit on WhatsApp"
```

Field types are `text`, `number`, `whatsapp`, `email`, and `choice`.
A WhatsApp field checks a valid 10-digit Indian number. On submit, the web
page validates every field, shows the progress count, fires the Google
Analytics `form_submit` and `generate_lead` events when analytics is set,
and opens WhatsApp with the filled details ready to send. The complete
example is `examples/hi.partha`.
