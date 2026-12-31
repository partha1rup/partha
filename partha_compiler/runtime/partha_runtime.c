#include <ctype.h>
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* Native runtime for compiled Partha programs. The same symbol names are
 * provided as host imports for WebAssembly builds. */

static char *partha_strdup_range(const char *text, size_t length) {
    char *copy = (char *)malloc(length + 1);
    if (!copy) {
        fprintf(stderr, "Partha runtime error: out of memory\n");
        exit(1);
    }
    memcpy(copy, text, length);
    copy[length] = '\0';
    return copy;
}

void partha_print_int(int64_t value) { printf("%lld\n", (long long)value); }
void partha_print_float(double value) { printf("%g\n", value); }
void partha_print_bool(bool value) { printf("%s\n", value ? "true" : "false"); }
void partha_print_string(const char *value) { printf("%s\n", value ? value : ""); }

char *partha_str_concat(const char *left, const char *right) {
    size_t left_len = strlen(left ? left : "");
    size_t right_len = strlen(right ? right : "");
    char *result = (char *)malloc(left_len + right_len + 1);
    if (!result) {
        fprintf(stderr, "Partha runtime error: out of memory\n");
        exit(1);
    }
    memcpy(result, left ? left : "", left_len);
    memcpy(result + left_len, right ? right : "", right_len + 1);
    return result;
}

char *partha_int_to_string(int64_t value) {
    char buffer[32];
    snprintf(buffer, sizeof(buffer), "%lld", (long long)value);
    return partha_strdup_range(buffer, strlen(buffer));
}

char *partha_float_to_string(double value) {
    char buffer[64];
    snprintf(buffer, sizeof(buffer), "%g", value);
    return partha_strdup_range(buffer, strlen(buffer));
}

char *partha_bool_to_string(bool value) {
    const char *text = value ? "true" : "false";
    return partha_strdup_range(text, strlen(text));
}

int64_t partha_string_length(const char *value) {
    return (int64_t)strlen(value ? value : "");
}

int64_t partha_string_to_int(const char *value) {
    if (!value) return 0;
    char *end = NULL;
    long long result = strtoll(value, &end, 10);
    if (end == value) {
        fprintf(stderr, "Partha runtime error: '%s' is not a whole number\n", value);
        exit(1);
    }
    return (int64_t)result;
}

double partha_string_to_float(const char *value) {
    if (!value) return 0.0;
    char *end = NULL;
    double result = strtod(value, &end);
    if (end == value) {
        fprintf(stderr, "Partha runtime error: '%s' is not a number\n", value);
        exit(1);
    }
    return result;
}

static char *partha_read_line(const char *prompt) {
    if (prompt && prompt[0]) {
        fputs(prompt, stdout);
        fflush(stdout);
    }
    size_t capacity = 128;
    size_t length = 0;
    char *buffer = (char *)malloc(capacity);
    if (!buffer) exit(1);
    int ch;
    while ((ch = getchar()) != EOF && ch != '\n') {
        if (length + 1 >= capacity) {
            capacity *= 2;
            char *grown = (char *)realloc(buffer, capacity);
            if (!grown) exit(1);
            buffer = grown;
        }
        buffer[length++] = (char)ch;
    }
    buffer[length] = '\0';
    return buffer;
}

char *partha_input_string(const char *prompt) { return partha_read_line(prompt); }

int64_t partha_input_int(const char *prompt) {
    char *line = partha_read_line(prompt);
    int64_t value = partha_string_to_int(line);
    free(line);
    return value;
}

double partha_input_float(const char *prompt) {
    char *line = partha_read_line(prompt);
    double value = partha_string_to_float(line);
    free(line);
    return value;
}

bool partha_input_bool(const char *prompt) {
    char *line = partha_read_line(prompt);
    for (char *p = line; *p; p++) *p = (char)tolower((unsigned char)*p);
    bool value = strcmp(line, "true") == 0 || strcmp(line, "sach") == 0 ||
                 strcmp(line, "haan") == 0 || strcmp(line, "1") == 0;
    free(line);
    return value;
}

void partha_panic_divide_by_zero(void) {
    fprintf(stderr, "Partha runtime error: division by zero\n");
    exit(1);
}

void partha_panic_index(int64_t index, int64_t length) {
    fprintf(stderr,
            "Partha runtime error: list index %lld is outside 0..%lld\n",
            (long long)index, (long long)(length - 1));
    exit(1);
}

void partha_write_int(int64_t value) { printf("%lld", (long long)value); fflush(stdout); }
void partha_write_float(double value) { printf("%g", value); fflush(stdout); }
void partha_write_bool(bool value) { fputs(value ? "true" : "false", stdout); fflush(stdout); }
void partha_write_string(const char *value) { fputs(value ? value : "", stdout); fflush(stdout); }

int64_t partha_string_compare(const char *left, const char *right) {
    int result = strcmp(left ? left : "", right ? right : "");
    if (result < 0) return -1;
    if (result > 0) return 1;
    return 0;
}

void partha_panic_out_of_memory(void) {
    fprintf(stderr, "Partha runtime error: out of memory\n");
    exit(1);
}
