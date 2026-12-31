from __future__ import annotations

import re

from .ast_nodes import *
from .diagnostics import ParthaError, Span
from .lexer import Lexer, Token

PRINT_WORDS = {"print", "say", "bolo", "likho"}
SHOW_WORDS = {"show", "dikhao"}
BOOL_WORDS = {"true": True, "sach": True, "haan": True, "false": False, "jhooth": False}
TYPE_ALIASES = {
    "number": "int", "integer": "int", "decimal": "float", "text": "string",
    "boolean": "bool", "void": "void", "int": "int", "float": "float",
    "string": "string", "bool": "bool", "list": "list",
}


class Parser:
    def __init__(self, source: str):
        self.source = source
        self.tokens = Lexer(source).tokenize()
        self.pos = 0
        self.language = "hinglish"
        self.multiword_names: set[str] = set()
        self.declared_names: set[str] = set()

    # Token helpers -----------------------------------------------------------
    def peek(self, offset: int = 0) -> Token:
        return self.tokens[min(self.pos + offset, len(self.tokens) - 1)]

    def advance(self) -> Token:
        tok = self.peek()
        if self.pos < len(self.tokens) - 1:
            self.pos += 1
        return tok

    def at_eof(self) -> bool:
        return self.peek().kind == "EOF"

    def check(self, kind: str, value: str | None = None) -> bool:
        tok = self.peek()
        return tok.kind == kind and (value is None or tok.value == value)

    def check_word(self, *words: str) -> bool:
        tok = self.peek()
        return tok.kind == "IDENT" and tok.lower() in words

    def words_ahead(self, phrase: str) -> bool:
        words = phrase.split()
        return all(
            self.peek(i).kind == "IDENT" and self.peek(i).lower() == word
            for i, word in enumerate(words)
        )

    def match_word(self, *words: str) -> Token | None:
        if self.check_word(*words):
            return self.advance()
        return None

    def match_phrase(self, phrase: str) -> bool:
        if not self.words_ahead(phrase):
            return False
        for _ in phrase.split():
            self.advance()
        return True

    def match_op(self, *ops: str) -> Token | None:
        if self.peek().kind == "OP" and self.peek().value in ops:
            return self.advance()
        return None

    def expect_op(self, op: str) -> Token:
        if not self.check("OP", op):
            self.error(f"expected '{op}'")
        return self.advance()

    def expect_ident(self, what: str = "a name") -> Token:
        if self.peek().kind != "IDENT":
            self.error(f"expected {what}")
        return self.advance()

    def error(self, message: str, hint: str | None = None):
        raise ParthaError(message, self.peek().span, hint)

    def skip_newlines(self) -> None:
        while self.check("NEWLINE"):
            self.advance()

    def expect_end(self) -> None:
        if self.check("NEWLINE"):
            self.advance()
        elif not (self.check("EOF") or self.check("DEDENT")):
            self.error(f"unexpected '{self.peek().value}'", "put one task on each line")

    # Entry point -------------------------------------------------------------
    def parse(self) -> Program:
        program = Program(language=self.language)
        self.skip_newlines()
        while not self.at_eof():
            if self.check_word("language", "bhasha"):
                self.advance()
                lang = self.expect_ident("a language name")
                self.language = lang.lower()
                program.language = self.language
                self.expect_end()
            elif self.check_word("struct", "class"):
                program.structs.append(self.parse_struct())
            elif self.check_word("extern"):
                program.functions.append(self.parse_extern())
            elif self.check_word("fn") or self.words_ahead("async fn"):
                program.functions.append(self.parse_function())
            else:
                stmt = self.parse_statement()
                if stmt is not None:
                    program.body.append(stmt)
            self.skip_newlines()
        return program

    def parse_block(self) -> list:
        self.match_op(":")
        if not self.check("NEWLINE"):
            # Inline block: if ready: say "go"
            stmt = self.parse_statement()
            return [stmt] if stmt is not None else []
        self.advance()  # NEWLINE
        if not self.check("INDENT"):
            self.error("expected an indented block", "indent the lines that belong to this task")
        self.advance()
        body = []
        self.skip_newlines()
        while not self.check("DEDENT") and not self.at_eof():
            stmt = self.parse_statement()
            if stmt is not None:
                body.append(stmt)
            self.skip_newlines()
        if self.check("DEDENT"):
            self.advance()
        return body

    def has_block_ahead(self) -> bool:
        if self.check("OP", ":"):
            return True
        return self.check("NEWLINE") and self.peek(1).kind == "INDENT"

    # Declarations ------------------------------------------------------------
    def parse_type(self) -> TypeRef:
        tok = self.expect_ident("a type name")
        name = TYPE_ALIASES.get(tok.lower(), tok.value)
        args: list[TypeRef] = []
        if self.match_op("["):
            args.append(self.parse_type())
            while self.match_op(","):
                args.append(self.parse_type())
            self.expect_op("]")
        return TypeRef(name, args, tok.span)

    def parse_struct(self) -> StructDecl:
        start = self.peek()
        self.advance()  # struct / class
        name = self.expect_ident("a struct name").value
        self.match_op(":")
        if self.check("NEWLINE"):
            self.advance()
        if not self.check("INDENT"):
            self.error("expected struct fields in an indented block")
        self.advance()
        fields: list[StructField] = []
        while not self.check("DEDENT") and not self.at_eof():
            field_tok = self.expect_ident("a field name")
            self.expect_op(":")
            field_type = self.parse_type()
            default = None
            if self.match_op("="):
                default = self.parse_expression()
            fields.append(StructField(field_tok.value, field_type, default, field_tok.span))
            self.expect_end()
            self.skip_newlines()
        if self.check("DEDENT"):
            self.advance()
        if not fields:
            raise ParthaError(f"struct '{name}' needs at least one field", start.span)
        return StructDecl(name=name, fields=fields, span=start.span)

    def parse_extern(self) -> Function:
        start = self.peek()
        self.advance()  # extern
        if self.peek().kind == "STRING":
            abi = self.advance().value
            if abi != "C":
                raise ParthaError(f"unsupported extern ABI '{abi}'", start.span, 'use extern "C"')
        return self.parse_function(external=True)

    def parse_function(self, external: bool = False) -> Function:
        start = self.peek()
        self.match_word("async")  # accepted syntax; v1 executes it synchronously
        if not self.match_word("fn"):
            self.error("expected 'fn'")
        name = self.expect_ident("a function name").value
        self.expect_op("(")
        params: list[Parameter] = []
        variadic = False
        if not self.check("OP", ")"):
            while True:
                if self.check("OP", ".") and self.peek(1).value == "." and self.peek(2).value == ".":
                    self.advance(); self.advance(); self.advance()
                    variadic = True
                    break
                p_tok = self.expect_ident("a parameter name")
                p_type = TypeRef("int", span=p_tok.span)
                if self.match_op(":"):
                    p_type = self.parse_type()
                params.append(Parameter(p_tok.value, p_type, p_tok.span))
                self.declared_names.add(p_tok.value)
                if not self.match_op(","):
                    break
        self.expect_op(")")
        return_type = TypeRef("void", span=start.span)
        if self.match_op("->"):
            return_type = self.parse_type()
        if external:
            self.expect_end()
            body = []
        else:
            body = self.parse_block()
        return Function(name=name, params=params, return_type=return_type, body=body, external=external, variadic=variadic, span=start.span)

    # Statements --------------------------------------------------------------
    def parse_statement(self):
        tok = self.peek()
        if tok.kind == "NEWLINE":
            self.advance()
            return None
        if self.check_word("fn") or self.words_ahead("async fn"):
            self.error("functions must be defined at the top level")
        if self.words_ahead("click par") or self.words_ahead("on click"):
            self.advance(); self.advance()
            return self.parse_statement()
        if self.words_ahead("message dikhao") or self.words_ahead("show message"):
            self.advance(); self.advance()
            value = self.parse_print_value()
            self.expect_end()
            return Message(value=value, span=tok.span)
        if self.check_word("import", "use"):
            self.advance()
            module = self.expect_ident("a module name").value
            while self.match_op("."):
                module += "." + self.expect_ident("a module name").value
            self.expect_end()
            if module not in {"math", "core", "partha.core"}:
                raise ParthaError(
                    f"module '{module}' is not available in Partha 1.0 core",
                    tok.span,
                    "core functions such as print, len, str, int, abs, min and max need no import",
                )
            return None
        if self.check_word("permission"):
            # Plain-language permission declaration; enforced by packaging tools.
            while not self.check("NEWLINE") and not self.at_eof():
                self.advance()
            self.expect_end()
            return None

        # Web / interface statements
        if self.words_ahead("analytics lagao") or self.words_ahead("add analytics"):
            self.advance(); self.advance()
            measurement_id = self.parse_text_or_rest()
            self.expect_end()
            return Analytics(measurement_id=measurement_id, span=tok.span)
        if self.words_ahead("badge dikhao") or self.words_ahead("show badge"):
            self.advance(); self.advance()
            text = self.parse_text_or_rest()
            self.expect_end()
            return Badge(text=text, span=tok.span)
        if self.words_ahead("bold text dikhao") or self.words_ahead("privacy text dikhao"):
            style = "bold" if self.check_word("bold") else "privacy"
            self.advance(); self.advance(); self.advance()
            value = self.parse_print_value()
            self.expect_end()
            return Text(value=value, style=style, span=tok.span)
        if self.words_ahead("step dikhao") or self.words_ahead("show step"):
            self.advance(); self.advance()
            parts = []
            while self.peek().kind == "STRING" and len(parts) < 2:
                parts.append(self.advance().value)
            if len(parts) != 2:
                self.error('step needs title and description, such as: step dikhao "Fill the form" "Six quick questions"')
            self.expect_end()
            return Step(title=parts[0], description=parts[1], span=tok.span)
        if self.words_ahead("form banao") or self.words_ahead("make form"):
            return self.parse_form()
        if self.words_ahead("page banao") or self.words_ahead("make page") or self.check_word("page"):
            return self.parse_page()
        if self.words_ahead("badi heading dikhao") or self.words_ahead("heading dikhao") or self.words_ahead("show heading") or self.check_word("heading", "h1"):
            return self.parse_heading()
        if self.words_ahead("text dikhao") or self.words_ahead("show text"):
            self.advance(); self.advance()
            value = self.parse_print_value()
            self.expect_end()
            return Text(value=value, span=tok.span)
        if self.words_ahead("section banao") or self.words_ahead("make section") or self.check_word("section"):
            if self.words_ahead("section banao") or self.words_ahead("make section"):
                self.advance(); self.advance()
            else:
                self.advance()
            title = self.parse_text_or_rest()
            self.expect_end()
            return Section(title=title, span=tok.span)
        if self.words_ahead("card banao") or self.words_ahead("make card") or self.check_word("card"):
            if self.words_ahead("card banao") or self.words_ahead("make card"):
                self.advance(); self.advance()
            else:
                self.advance()
            parts = []
            while self.peek().kind == "STRING" and len(parts) < 3:
                parts.append(self.advance().value)
            if len(parts) != 3:
                self.error('card needs title, price and description, such as: card banao "Marketing" "Rs 999" "Learn marketing"')
            self.expect_end()
            return Card(title=parts[0], price=parts[1], description=parts[2], span=tok.span)
        if self.is_link_start():
            return self.parse_link()
        if self.is_button_start():
            return self.parse_button()

        # Print / show
        if tok.kind == "IDENT" and tok.lower() in PRINT_WORDS | SHOW_WORDS:
            self.advance()
            value = self.parse_print_value()
            self.expect_end()
            return Print(value=value, display=tok.lower() in SHOW_WORDS, span=tok.span)

        # Control flow
        if self.check_word("if", "agar"):
            return self.parse_if()
        if self.check_word("while") or self.words_ahead("jab tak"):
            return self.parse_while()
        if self.check_word("repeat", "dohrao") or self.is_repeat_start():
            return self.parse_repeat()
        if self.check_word("for", "har"):
            return self.parse_for()
        if self.check_word("return") or self.words_ahead("wapas do") or self.words_ahead("return karo"):
            self.advance()
            if self.check_word("do", "karo"):
                self.advance()
            value = None
            if not self.check("NEWLINE") and not self.check("DEDENT") and not self.at_eof():
                value = self.parse_expression()
            self.expect_end()
            return Return(value=value, span=tok.span)
        if self.check_word("break", "roko") or self.words_ahead("band karo"):
            self.advance()
            self.match_word("karo")
            self.expect_end()
            return Break(span=tok.span)
        if self.check_word("continue") or self.words_ahead("aage badho"):
            self.advance()
            self.match_word("badho")
            self.expect_end()
            return Continue(span=tok.span)

        # Easy list declaration: skills mein ye rakho / indented items
        if self.is_easy_list_start():
            return self.parse_easy_list()

        # Ask / input
        if self.is_ask_start():
            return self.parse_ask()

        # Remember / declarations / assignments
        stmt = self.try_parse_declaration_or_assignment()
        if stmt is not None:
            return stmt

        # Expression statement, normally a function call.
        value = self.parse_expression()
        self.expect_end()
        return ExprStmt(value=value, span=tok.span)

    def _expect_string(self, what: str) -> str:
        if self.peek().kind != "STRING":
            self.error(f"expected {what} in double quotes")
        return self.advance().value

    def _expect_number(self, what: str) -> int:
        if self.peek().kind != "NUMBER":
            self.error(f"expected {what}")
        return int(float(self.advance().value))

    def parse_form(self) -> Form:
        start = self.peek()
        self.advance(); self.advance()  # form banao / make form
        form = Form(title=self.parse_text_or_rest(), span=start.span)
        if not self.has_block_ahead():
            self.error("form needs details in an indented block")
        self.match_op(":")
        if self.check("NEWLINE"):
            self.advance()
        if not self.check("INDENT"):
            self.error("expected form details in an indented block")
        self.advance()
        self.skip_newlines()
        while not self.check("DEDENT") and not self.at_eof():
            if self.words_ahead("whatsapp par bhejo"):
                self.advance(); self.advance(); self.advance()
                form.whatsapp_number = self._expect_string("the WhatsApp number")
                self.expect_end()
            elif self.words_ahead("message ki pehli line"):
                for _ in range(4):
                    self.advance()
                form.message_first_line = self._expect_string("the first message line")
                self.expect_end()
            elif self.words_ahead("message ki aakhri line"):
                for _ in range(4):
                    self.advance()
                form.message_last_line = self._expect_string("the last message line")
                self.expect_end()
            elif self.words_ahead("field banao") or self.words_ahead("choice banao"):
                form.fields.append(self.parse_form_field(choice=self.check_word("choice")))
            elif self.words_ahead("submit button banao"):
                self.advance(); self.advance(); self.advance()
                form.submit_label = self.parse_text_or_rest()
                self.expect_end()
            elif self.words_ahead("submit ke baad text"):
                for _ in range(4):
                    self.advance()
                form.after_text = self._expect_string("the text after submit")
                self.expect_end()
            elif self.words_ahead("secure text dikhao"):
                self.advance(); self.advance(); self.advance()
                form.secure_text = self._expect_string("the secure text")
                self.expect_end()
            else:
                self.error("unknown form detail", "use field banao, choice banao, whatsapp par bhejo, or submit button banao")
            self.skip_newlines()
        if self.check("DEDENT"):
            self.advance()
        return form

    def parse_form_field(self, choice: bool = False) -> FormField:
        start = self.peek()
        self.advance(); self.advance()  # field/choice banao
        form_field = FormField(
            label=self.parse_text_or_rest(),
            field_type="choice" if choice else "text",
            span=start.span,
        )
        if not self.has_block_ahead():
            self.expect_end()
            return form_field
        self.match_op(":")
        if self.check("NEWLINE"):
            self.advance()
        if not self.check("INDENT"):
            self.error("expected field details in an indented block")
        self.advance()
        self.skip_newlines()
        while not self.check("DEDENT") and not self.at_eof():
            if self.check_word("type"):
                self.advance()
                form_field.field_type = self.expect_ident("a field type").lower()
                self.expect_end()
            elif self.check_word("placeholder"):
                self.advance()
                form_field.placeholder = self._expect_string("the placeholder")
                self.expect_end()
            elif self.check_word("hint"):
                self.advance()
                form_field.hint = self._expect_string("the hint")
                self.expect_end()
            elif self.words_ahead("galti par bolo"):
                self.advance(); self.advance(); self.advance()
                form_field.error = self._expect_string("the error message")
                self.expect_end()
            elif self.words_ahead("message mein naam"):
                self.advance(); self.advance(); self.advance()
                form_field.message_name = self._expect_string("the message name")
                self.expect_end()
            elif self.words_ahead("kam se kam"):
                self.advance(); self.advance(); self.advance()
                form_field.min_length = self._expect_number("the minimum length")
                self.match_word("akshar", "letters")
                self.expect_end()
            elif self.words_ahead("zyada se zyada"):
                self.advance(); self.advance(); self.advance()
                form_field.max_length = self._expect_number("the maximum length")
                self.match_word("akshar", "letters")
                self.expect_end()
            elif self.check_word("umar", "value", "range"):
                self.advance()
                form_field.min_value = self._expect_number("the minimum value")
                self.match_word("se", "to")
                form_field.max_value = self._expect_number("the maximum value")
                self.match_word("tak")
                self.expect_end()
            elif self.words_ahead("zaroori hai"):
                self.advance(); self.advance()
                form_field.required = True
                self.expect_end()
            elif self.check_word("option"):
                self.advance()
                form_field.options.append(self._expect_string("an option"))
                self.expect_end()
            else:
                self.error("unknown field detail", "use type, placeholder, hint, galti par bolo, or option")
            self.skip_newlines()
        if self.check("DEDENT"):
            self.advance()
        return form_field

    def parse_page(self) -> Page:
        start = self.peek()
        if self.words_ahead("page banao") or self.words_ahead("make page"):
            self.advance(); self.advance()
        else:
            self.advance()
        title = self.parse_text_or_rest()
        self.expect_end()
        return Page(title=title, span=start.span)

    def parse_heading(self) -> Heading:
        start = self.peek()
        if self.words_ahead("badi heading dikhao"):
            self.advance(); self.advance(); self.advance()
        elif self.words_ahead("heading dikhao") or self.words_ahead("show heading"):
            self.advance(); self.advance()
        else:
            self.advance()
        value = self.parse_print_value()
        self.expect_end()
        return Heading(value=value, level=1, span=start.span)

    def parse_text_or_rest(self) -> str:
        if self.peek().kind == "STRING":
            return self.advance().value
        words = []
        while self.peek().kind in {"IDENT", "NUMBER"}:
            words.append(self.advance().value)
        if not words:
            self.error("expected text")
        return " ".join(words)

    def is_link_start(self) -> bool:
        return (
            self.words_ahead("link banao")
            or self.words_ahead("make a link")
            or self.words_ahead("make link")
            or (self.check_word("link") and self.peek(1).kind == "STRING")
            or (self.peek().kind == "STRING" and self.peek(1).kind == "IDENT" and self.peek(1).lower() == "naam")
        )

    def parse_link(self) -> Link:
        start = self.peek()
        label: str
        if self.peek().kind == "STRING":
            label = self.advance().value
            # "Label" naam ka link banao
            for _ in range(4):
                self.expect_ident()
        elif self.words_ahead("make a link called"):
            for _ in range(4):
                self.advance()
            label = self.parse_text_or_rest()
        elif self.words_ahead("make a link") or self.words_ahead("make link"):
            self.advance(); self.advance()
            self.match_word("a")
            self.match_word("called")
            label = self.parse_text_or_rest()
        elif self.words_ahead("link banao"):
            self.advance(); self.advance()
            label = self.parse_text_or_rest()
        else:  # link "Label" ...
            self.advance()
            label = self.parse_text_or_rest()

        url = None
        new_tab = False
        # One-line destination.
        if self.words_ahead("goes to") or self.words_ahead("jaye") or self.check_word("pata", "url", "href"):
            if self.words_ahead("goes to"):
                self.advance(); self.advance()
            else:
                self.advance()
            url = self.parse_expression()
            if self.words_ahead("open in a new tab") or self.words_ahead("naye tab mein khule") or self.words_ahead("naye tab mein kholo"):
                while not self.check("NEWLINE") and not self.at_eof():
                    self.advance()
                new_tab = True
            self.expect_end()
            return Link(label=label, url=url, new_tab=new_tab, span=start.span)

        if self.has_block_ahead():
            self.match_op(":")
            if self.check("NEWLINE"):
                self.advance()
            if not self.check("INDENT"):
                self.error("expected link details in an indented block")
            self.advance()
            while not self.check("DEDENT") and not self.at_eof():
                line_words = []
                # Destination line.
                if self.words_ahead("goes to"):
                    self.advance(); self.advance()
                    url = self.parse_expression()
                elif self.check_word("jaye", "pata", "url", "href", "address"):
                    self.advance()
                    url = self.parse_expression()
                else:
                    while self.peek().kind == "IDENT":
                        line_words.append(self.advance().lower())
                    if "naye" in line_words or "new" in line_words:
                        new_tab = True
                    elif line_words:
                        self.error("unknown link detail: " + " ".join(line_words))
                self.expect_end()
                self.skip_newlines()
            if self.check("DEDENT"):
                self.advance()
        else:
            self.expect_end()

        if url is None:
            raise ParthaError("link ka pata nahi mila / link destination is missing", start.span,
                              'add a line such as: jaye https://example.com')
        return Link(label=label, url=url, new_tab=new_tab, span=start.span)

    def is_button_start(self) -> bool:
        return (
            self.words_ahead("button banao")
            or self.words_ahead("make a button")
            or self.words_ahead("make button")
            or (self.check_word("button") and self.peek(1).kind == "STRING")
        )

    def parse_button(self) -> Button:
        start = self.peek()
        if self.words_ahead("button banao"):
            self.advance(); self.advance()
        elif self.words_ahead("make a button called"):
            for _ in range(4):
                self.advance()
        elif self.words_ahead("make a button") or self.words_ahead("make button"):
            self.advance(); self.advance(); self.match_word("a"); self.match_word("called")
        else:
            self.advance()
        label = self.parse_text_or_rest()
        actions = self.parse_block() if self.has_block_ahead() else []
        if not actions:
            self.expect_end()
        return Button(label=label, actions=actions, span=start.span)

    def parse_if(self) -> If:
        start = self.peek()
        self.advance()  # if / agar
        condition = self.parse_condition()
        then_body = self.parse_block()
        else_body: list = []
        if self.words_ahead("nahi to agar") or self.words_ahead("else if") or self.check_word("elif"):
            # Convert elif chain into a nested if in the else branch. The
            # nested parser expects if/agar, so rewrite the current token
            # position by consuming the elif words and parsing manually.
            if self.words_ahead("nahi to agar"):
                self.advance(); self.advance()
            elif self.words_ahead("else if"):
                self.advance()
            else:
                # elif -> consume it, then parse as an if without the keyword.
                self.advance()
                cond = self.parse_condition()
                body = self.parse_block()
                nested_else: list = []
                if self.check_word("else", "otherwise") or self.words_ahead("nahi to"):
                    if self.words_ahead("nahi to"):
                        self.advance(); self.advance()
                    else:
                        self.advance()
                    nested_else = self.parse_block()
                else_body = [If(condition=cond, then_body=body, else_body=nested_else, span=start.span)]
                return If(condition=condition, then_body=then_body, else_body=else_body, span=start.span)
            else_body = [self.parse_if()]
        elif self.check_word("else", "otherwise") or self.words_ahead("nahi to"):
            if self.words_ahead("nahi to"):
                self.advance(); self.advance()
            else:
                self.advance()
            else_body = self.parse_block()
        return If(condition=condition, then_body=then_body, else_body=else_body, span=start.span)

    def parse_while(self) -> While:
        start = self.peek()
        if self.words_ahead("jab tak"):
            self.advance(); self.advance()
        else:
            self.advance()
        condition = self.parse_condition()
        body = self.parse_block()
        return While(condition=condition, body=body, span=start.span)

    def is_repeat_start(self) -> bool:
        return self.peek().kind == "NUMBER" and self.peek(1).kind == "IDENT" and self.peek(1).lower() == "baar"

    def parse_repeat(self) -> Repeat:
        start = self.peek()
        if self.is_repeat_start():
            count = self.parse_expression()
            self.advance()  # baar
            self.match_word("dohrao", "repeat")
        elif self.check_word("dohrao"):
            self.advance()
            count = self.parse_expression()
            self.match_word("baar", "times")
        else:
            self.advance()  # repeat
            count = self.parse_expression()
            self.match_word("times", "baar")
        body = self.parse_block()
        return Repeat(count=count, body=body, span=start.span)

    def parse_for(self) -> object:
        start = self.peek()
        hindi = self.check_word("har")
        self.advance()
        name = self.expect_ident("a loop variable name").value
        self.declared_names.add(name)
        if hindi and self.words_ahead("ke liye"):
            self.advance(); self.advance()
            iterable_name = name + "s" if name + "s" in self.declared_names else name
            body = self.parse_block()
            return ForEach(name=name, iterable=Variable(name=iterable_name, span=start.span), body=body, span=start.span)
        if self.check_word("in", "mein"):
            self.advance()
            first = self.parse_expression()
            if self.check_word("to", "tak"):
                self.advance()
                end = self.parse_expression()
                body = self.parse_block()
                return ForRange(name=name, start=first, end=end, body=body, span=start.span)
            body = self.parse_block()
            return ForEach(name=name, iterable=first, body=body, span=start.span)
        # har number 1 se 5 tak
        first = self.parse_expression()
        if self.match_word("se", "to"):
            end = self.parse_expression()
            self.match_word("tak")
            body = self.parse_block()
            return ForRange(name=name, start=first, end=end, body=body, span=start.span)
        self.error("expected 'in', 'ke liye', or a range such as '1 se 5 tak'")

    def is_easy_list_start(self) -> bool:
        return (
            self.peek().kind == "IDENT"
            and self.peek(1).kind == "IDENT" and self.peek(1).lower() == "mein"
            and self.peek(2).kind == "IDENT" and self.peek(2).lower() in {"ye", "yeh"}
        )

    def parse_easy_list(self) -> VarDecl:
        start = self.peek()
        name = self.advance().value
        self.advance()  # mein
        self.advance()  # ye
        self.match_word("cheezein", "items")
        if not self.match_word("rakho"):
            self.error("expected 'rakho' after the list name")
        self.match_op(":")
        if self.check("NEWLINE"):
            self.advance()
        if not self.check("INDENT"):
            self.error("expected list items in an indented block")
        self.advance()
        items = []
        while not self.check("DEDENT") and not self.at_eof():
            items.append(self.parse_expression())
            self.expect_end()
            self.skip_newlines()
        if self.check("DEDENT"):
            self.advance()
        self.declared_names.add(name)
        return VarDecl(name=name, value=ListLiteral(items=items, span=start.span), span=start.span)

    def is_ask_start(self) -> bool:
        if self.check_word("ask"):
            return True
        # name puchho ... / name number puchho ...
        if self.peek().kind == "IDENT":
            for offset in (1, 2):
                tok = self.peek(offset)
                if tok.kind == "IDENT" and tok.lower() == "puchho":
                    return True
        return False

    def parse_ask(self) -> VarDecl:
        start = self.peek()
        input_type = "string"
        if self.check_word("ask"):
            self.advance()
            name = self.expect_ident("a variable name").value
            if self.match_word("as"):
                type_tok = self.expect_ident("an input type")
                input_type = TYPE_ALIASES.get(type_tok.lower(), type_tok.lower())
        else:
            name = self.advance().value
            if self.check_word("number", "int", "decimal", "float", "text", "string"):
                type_tok = self.advance()
                input_type = TYPE_ALIASES.get(type_tok.lower(), type_tok.lower())
            if not self.match_word("puchho"):
                self.error("expected 'puchho'")
        prompt = ""
        if self.peek().kind == "STRING":
            prompt = self.advance().value
        self.expect_end()
        self.declared_names.add(name)
        return VarDecl(
            name=name,
            value=InputExpr(prompt=prompt, input_type=input_type, span=start.span),
            declared_type=TypeRef(input_type, span=start.span),
            span=start.span,
        )

    def line_tokens(self) -> list[Token]:
        result = []
        offset = 0
        while True:
            tok = self.peek(offset)
            if tok.kind in {"NEWLINE", "EOF", "DEDENT", "INDENT"}:
                break
            result.append(tok)
            offset += 1
        return result

    def try_parse_declaration_or_assignment(self):
        start = self.peek()
        words = [t.lower() if t.kind == "IDENT" else t.value for t in self.line_tokens()]

        # remember name as value / remember multi word name is value
        if self.check_word("remember"):
            self.advance()
            name_tokens = []
            while self.peek().kind == "IDENT" and self.peek().lower() not in {"as", "is", "hai"}:
                name_tokens.append(self.advance().value)
            if not name_tokens:
                self.error("expected a variable name after 'remember'")
            if not self.match_word("as", "is", "hai"):
                self.error("expected 'as' after the variable name")
            name = " ".join(name_tokens)
            value = self.parse_expression()
            self.expect_end()
            return self.make_decl(name, value, start.span)

        # yaad rakho name hai value
        if self.words_ahead("yaad rakho"):
            self.advance(); self.advance()
            name_tokens = []
            while self.peek().kind == "IDENT" and self.peek().lower() not in {"hai", "is", "as"}:
                name_tokens.append(self.advance().value)
            if not name_tokens or not self.match_word("hai", "is", "as"):
                self.error("expected a name and 'hai', such as: yaad rakho naam hai \"Partha\"")
            name = " ".join(name_tokens)
            value = self.parse_expression()
            self.expect_end()
            return self.make_decl(name, value, start.span)

        # name ko value yaad rakho / name ko value rakho
        if len(words) >= 4 and "ko" in words and words[-1] == "rakho":
            ko_index = words.index("ko")
            if ko_index >= 1 and all(self.peek(i).kind == "IDENT" for i in range(ko_index)):
                name = " ".join(self.advance().value for _ in range(ko_index))
                self.advance()  # ko
                value = self.parse_expression()
                self.match_word("yaad")
                if not self.match_word("rakho"):
                    self.error("expected 'rakho' at the end")
                self.expect_end()
                return self.make_decl(name, value, start.span)

        # count mein 1 jodo / ghatao
        if len(words) >= 4 and words[1] == "mein" and words[-1] in {"jodo", "ghatao"}:
            name = self.advance().value
            self.advance()  # mein
            amount = self.parse_expression()
            op_tok = self.advance()
            self.expect_end()
            op = "+" if op_tok.lower() == "jodo" else "-"
            value = Binary(op=op, left=Variable(name=name, span=start.span), right=amount, span=start.span)
            return Assign(name=name, value=value, span=start.span)

        # object.field = value / object.field += value
        if (
            self.peek().kind == "IDENT"
            and self.peek(1).kind == "OP" and self.peek(1).value == "."
            and self.peek(2).kind == "IDENT"
            and self.peek(3).kind == "OP" and self.peek(3).value in {"=", "+=", "-=", "*=", "/=", "%="}
        ):
            target_name = self.advance().value
            self.advance()  # .
            field_name = self.advance().value
            op = self.advance().value
            value = self.parse_expression()
            self.expect_end()
            if op != "=":
                current = Member(target=Variable(name=target_name, span=start.span), field_name=field_name, span=start.span)
                value = Binary(op=op[0], left=current, right=value, span=start.span)
            return MemberAssign(target_name=target_name, field_name=field_name, value=value, span=start.span)

        # let/var/const name [: type] = value
        if self.check_word("let", "var", "const"):
            keyword = self.advance().lower()
            name = self.expect_ident("a variable name").value
            declared = None
            if self.match_op(":"):
                declared = self.parse_type()
            self.expect_op("=")
            value = self.parse_expression()
            self.expect_end()
            return self.make_decl(name, value, start.span, declared, keyword == "const")

        # name [: type] = value, or name += value
        if self.peek().kind == "IDENT":
            # Look ahead without consuming when this is a call/expression.
            offset = 1
            declared = None
            if self.peek(offset).kind == "OP" and self.peek(offset).value == ":":
                # Could be a typed declaration; only treat it as one when an
                # '=' follows the type on this line.
                line = self.line_tokens()
                if any(t.kind == "OP" and t.value == "=" for t in line):
                    name = self.advance().value
                    self.advance()  # :
                    declared = self.parse_type()
                    self.expect_op("=")
                    value = self.parse_expression()
                    self.expect_end()
                    return self.make_decl(name, value, start.span, declared)
                return None
            if self.peek(offset).kind == "OP" and self.peek(offset).value in {"=", "+=", "-=", "*=", "/=", "%="}:
                name = self.advance().value
                op = self.advance().value
                value = self.parse_expression()
                self.expect_end()
                if op == "=" and name not in self.declared_names:
                    return self.make_decl(name, value, start.span)
                if op != "=":
                    value = Binary(op=op[0], left=Variable(name=name, span=start.span), right=value, span=start.span)
                return Assign(name=name, value=value, span=start.span)
        return None

    def make_decl(self, name: str, value, span: Span, declared: TypeRef | None = None, constant: bool = False) -> VarDecl:
        self.declared_names.add(name)
        if " " in name:
            self.multiword_names.add(name)
        return VarDecl(name=name, value=value, declared_type=declared, constant=constant, span=span)

    # Conditions and expressions ---------------------------------------------
    def parse_condition(self):
        start = self.peek()
        left = self.parse_expression()
        # Hindi pattern: umar 18 ya zyada hai / umar 18 se kam hai
        if self.peek().kind in {"NUMBER", "STRING", "URL"} or (
            self.peek().kind == "IDENT" and self.peek().lower() not in {"hai", "is"}
            and self.peek(1).kind == "IDENT" and self.peek(1).lower() in {"ya", "se", "ke"}
        ):
            save = self.pos
            right = self.parse_primary()
            phrase = None
            if self.words_ahead("ya zyada"):
                phrase = ">="; self.advance(); self.advance()
            elif self.words_ahead("se zyada"):
                phrase = ">"; self.advance(); self.advance()
            elif self.words_ahead("ya kam"):
                phrase = "<="; self.advance(); self.advance()
            elif self.words_ahead("se kam"):
                phrase = "<"; self.advance(); self.advance()
            elif self.words_ahead("ke barabar"):
                phrase = "=="; self.advance(); self.advance()
            if phrase:
                self.match_word("hai", "is")
                return Binary(op=phrase, left=left, right=right, span=start.span)
            self.pos = save
        # English pattern already parsed as equality: age is 18 or more
        if isinstance(left, Binary) and left.op == "==":
            if self.words_ahead("or more"):
                self.advance(); self.advance(); left.op = ">="
            elif self.words_ahead("or less"):
                self.advance(); self.advance(); left.op = "<="
        self.match_word("hai")
        return left

    def parse_print_value(self):
        # Bare sentence: bolo Hello doston, main Partha hun (commas are not
        # tokens in Easy Mode, so this is a sequence of bare words/numbers).
        line = self.line_tokens()
        if len(line) > 1 and all(t.kind in {"IDENT", "NUMBER"} for t in line):
            # But preserve expressions such as: bolo naam aur umar
            lowers = [t.lower() for t in line if t.kind == "IDENT"]
            if not any(w in {"aur", "and", "plus", "minus", "guna", "bhaag"} for w in lowers):
                words = [self.advance().value for _ in line]
                return Literal(value=" ".join(words), literal_type="string", span=line[0].span)
        return self.parse_expression()

    def parse_expression(self):
        return self.parse_or()

    def parse_or(self):
        left = self.parse_and()
        while True:
            if self.check_word("or", "ya"):
                # Do not consume "or more" / "ya zyada" in conditions.
                nxt = self.peek(1)
                if nxt.kind == "IDENT" and nxt.lower() in {"more", "less", "zyada", "kam"}:
                    break
                start = self.advance()
                right = self.parse_and()
                left = Binary(op="or", left=left, right=right, span=start.span)
            else:
                break
        return left

    def parse_and(self):
        left = self.parse_equality()
        while self.check_word("and", "aur"):
            start = self.advance()
            right = self.parse_equality()
            left = Binary(op="and", left=left, right=right, span=start.span)
        return left

    def parse_equality(self):
        left = self.parse_comparison()
        while True:
            if self.peek().kind == "OP" and self.peek().value in {"==", "!="}:
                start = self.advance()
                right = self.parse_comparison()
                left = Binary(op=start.value, left=left, right=right, span=start.span)
            elif self.check_word("is") and not self.words_ahead("is not"):
                start = self.advance()
                right = self.parse_comparison()
                left = Binary(op="==", left=left, right=right, span=start.span)
            elif self.words_ahead("is not"):
                start = self.peek(); self.advance(); self.advance()
                right = self.parse_comparison()
                left = Binary(op="!=", left=left, right=right, span=start.span)
            else:
                break
        return left

    def parse_comparison(self):
        left = self.parse_additive()
        while self.peek().kind == "OP" and self.peek().value in {"<", ">", "<=", ">="}:
            start = self.advance()
            right = self.parse_additive()
            left = Binary(op=start.value, left=left, right=right, span=start.span)
        return left

    def parse_additive(self):
        left = self.parse_multiplicative()
        while True:
            if self.peek().kind == "OP" and self.peek().value in {"+", "-"}:
                start = self.advance()
                op = start.value
            elif self.check_word("plus"):
                start = self.advance(); op = "+"
            elif self.check_word("minus"):
                start = self.advance(); op = "-"
            else:
                break
            right = self.parse_multiplicative()
            left = Binary(op=op, left=left, right=right, span=start.span)
        return left

    def parse_multiplicative(self):
        left = self.parse_unary()
        while True:
            if self.peek().kind == "OP" and self.peek().value in {"*", "/", "%"}:
                start = self.advance(); op = start.value
            elif self.check_word("guna", "times"):
                start = self.advance(); op = "*"
            elif self.check_word("bhaag"):
                start = self.advance(); op = "/"
            elif self.words_ahead("divided by"):
                start = self.peek(); self.advance(); self.advance(); op = "/"
            else:
                break
            right = self.parse_unary()
            left = Binary(op=op, left=left, right=right, span=start.span)
        return left

    def parse_unary(self):
        tok = self.peek()
        if self.match_op("-"):
            return Unary(op="-", operand=self.parse_unary(), span=tok.span)
        if self.check_word("not", "nahi"):
            # "nahi to" is else, not negation, and is handled before here.
            if not self.words_ahead("nahi to"):
                self.advance()
                return Unary(op="not", operand=self.parse_unary(), span=tok.span)
        return self.parse_postfix()

    def parse_postfix(self):
        expr = self.parse_primary()
        while True:
            if self.match_op("["):
                index = self.parse_expression()
                self.expect_op("]")
                expr = Index(target=expr, index=index, span=expr.span)
            elif self.match_op("."):
                member = self.expect_ident("a property name")
                if member.lower() in {"length", "len", "size"}:
                    expr = Call(name="len", args=[expr], span=member.span)
                else:
                    expr = Member(target=expr, field_name=member.value, span=member.span)
            else:
                break
        return expr

    def parse_primary(self):
        tok = self.peek()
        if tok.kind == "NUMBER":
            self.advance()
            if "." in tok.value:
                return Literal(value=float(tok.value), literal_type="float", span=tok.span)
            return Literal(value=int(tok.value), literal_type="int", span=tok.span)
        if tok.kind == "STRING":
            self.advance()
            return self.string_expression(tok.value, tok.span)
        if tok.kind == "URL":
            self.advance()
            return Literal(value=tok.value, literal_type="string", span=tok.span)
        if self.match_op("("):
            expr = self.parse_expression()
            self.expect_op(")")
            return expr
        if self.match_op("["):
            items = []
            if not self.check("OP", "]"):
                while True:
                    items.append(self.parse_expression())
                    if not self.match_op(","):
                        break
            self.expect_op("]")
            return ListLiteral(items=items, span=tok.span)
        if tok.kind == "IDENT":
            lower = tok.lower()
            if lower in BOOL_WORDS:
                self.advance()
                return Literal(value=BOOL_WORDS[lower], literal_type="bool", span=tok.span)
            # Longest declared multi-word variable name wins.
            best = None
            for name in self.multiword_names:
                words = name.split()
                if all(
                    self.peek(i).kind == "IDENT" and self.peek(i).value == word
                    for i, word in enumerate(words)
                ):
                    if best is None or len(words) > len(best.split()):
                        best = name
            if best:
                for _ in best.split():
                    self.advance()
                return Variable(name=best, span=tok.span)
            name = self.advance().value
            if self.match_op("("):
                args = []
                if not self.check("OP", ")"):
                    while True:
                        args.append(self.parse_expression())
                        if not self.match_op(","):
                            break
                self.expect_op(")")
                return Call(name=name, args=args, span=tok.span)
            return Variable(name=name, span=tok.span)
        self.error(f"expected a value, found '{tok.value or tok.kind}'")

    def string_expression(self, text: str, span: Span):
        parts = re.split(r"\{([A-Za-z_][A-Za-z0-9_ ]*)\}", text)
        if len(parts) == 1:
            return Literal(value=text, literal_type="string", span=span)
        expr = None
        for i, part in enumerate(parts):
            if i % 2 == 0:
                if part == "":
                    continue
                node = Literal(value=part, literal_type="string", span=span)
            else:
                node = ToString(operand=Variable(name=part.strip(), span=span), span=span)
            expr = node if expr is None else Binary(op="+", left=expr, right=node, span=span)
        return expr if expr is not None else Literal(value="", literal_type="string", span=span)
