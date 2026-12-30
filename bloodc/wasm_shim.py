WASM_SHIM = r'''
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdarg.h>

__attribute__((import_module("env"), import_name("blood_write")))
void blood_host_write(const char* ptr, int len);

typedef struct FILE FILE;
#define stdin ((FILE*)0)
#define stdout ((FILE*)0)
#define stderr ((FILE*)0)
#define NULL ((void*)0)
#define CLOCKS_PER_SEC 1000
#define SEEK_SET 0
#define SEEK_END 2
typedef int64_t clock_t;
typedef int64_t ssize_t;

static unsigned char blood_heap[16 * 1024 * 1024];
static size_t blood_heap_pos = 0;
static void* malloc(size_t size) {
    size = (size + 15) & ~(size_t)15;
    if (blood_heap_pos + size > sizeof(blood_heap)) __builtin_trap();
    void* ptr = blood_heap + blood_heap_pos;
    blood_heap_pos += size;
    return ptr;
}
static void* calloc(size_t count, size_t size) {
    void* ptr = malloc(count * size);
    unsigned char* p = (unsigned char*)ptr;
    for (size_t i = 0; i < count * size; i++) p[i] = 0;
    return ptr;
}
static void free(void* ptr) { (void)ptr; }
static void* memcpy(void* dst, const void* src, size_t n) {
    unsigned char* d = (unsigned char*)dst;
    const unsigned char* s = (const unsigned char*)src;
    for (size_t i = 0; i < n; i++) d[i] = s[i];
    return dst;
}
static void* memmove(void* dst, const void* src, size_t n) {
    unsigned char* d = (unsigned char*)dst;
    const unsigned char* s = (const unsigned char*)src;
    if (d < s) { for (size_t i = 0; i < n; i++) d[i] = s[i]; }
    else { for (size_t i = n; i > 0; i--) d[i - 1] = s[i - 1]; }
    return dst;
}
static void* memset(void* dst, int value, size_t n) {
    unsigned char* d = (unsigned char*)dst;
    for (size_t i = 0; i < n; i++) d[i] = (unsigned char)value;
    return dst;
}
static void* realloc(void* old, size_t size) {
    void* ptr = malloc(size);
    if (old) memcpy(ptr, old, size);
    return ptr;
}
static size_t strlen(const char* s) {
    size_t n = 0;
    while (s[n]) n++;
    return n;
}
static int strcmp(const char* a, const char* b) {
    while (*a && *a == *b) { a++; b++; }
    return (unsigned char)*a - (unsigned char)*b;
}
static int strncmp(const char* a, const char* b, size_t n) {
    for (size_t i = 0; i < n; i++) {
        if (a[i] != b[i] || !a[i]) return (unsigned char)a[i] - (unsigned char)b[i];
    }
    return 0;
}
static char* strcpy(char* dst, const char* src) {
    size_t i = 0;
    while ((dst[i] = src[i])) i++;
    return dst;
}
static char* strstr(const char* haystack, const char* needle) {
    if (!*needle) return (char*)haystack;
    for (const char* p = haystack; *p; p++) {
        size_t i = 0;
        while (needle[i] && p[i] == needle[i]) i++;
        if (!needle[i]) return (char*)p;
    }
    return NULL;
}
static char* strdup(const char* s) {
    size_t n = strlen(s) + 1;
    char* out = (char*)malloc(n);
    memcpy(out, s, n);
    return out;
}
static void exit(int code) { (void)code; __builtin_trap(); }
static char* getenv(const char* name) { (void)name; return NULL; }
static FILE* fopen(const char* path, const char* mode) {
    (void)path; (void)mode; return NULL;
}
static int fseek(FILE* f, long offset, int whence) {
    (void)f; (void)offset; (void)whence; return -1;
}
static long ftell(FILE* f) { (void)f; return 0; }
static size_t fread(void* ptr, size_t size, size_t count, FILE* f) {
    (void)ptr; (void)size; (void)count; (void)f; return 0;
}
static int fputs(const char* s, FILE* f) { (void)s; (void)f; return 0; }
static int fclose(FILE* f) { (void)f; return 0; }
static ssize_t getline(char** line, size_t* cap, FILE* f) {
    (void)line; (void)cap; (void)f; return -1;
}
static uint32_t blood_rand_state = 123456789;
static void srand(unsigned seed) { blood_rand_state = seed ? seed : 1; }
static int rand(void) {
    blood_rand_state = blood_rand_state * 1664525u + 1013904223u;
    return (int)(blood_rand_state >> 1);
}
static clock_t clock(void) { return 0; }
static int64_t time(void* t) { (void)t; return 0; }
static long long llabs(long long value) { return value < 0 ? -value : value; }
static double fabs(double value) { return __builtin_fabs(value); }
static double sqrt(double value) { return __builtin_sqrt(value); }
static double blood_fabs(double v) { return v < 0 ? -v : v; }
static double sin(double x) {
    double pi = 3.141592653589793;
    while (x > pi) x -= 2.0 * pi;
    while (x < -pi) x += 2.0 * pi;
    double term = x, sum = x;
    for (int i = 1; i < 10; i++) {
        term *= -x * x / ((2.0 * i) * (2.0 * i + 1.0));
        sum += term;
    }
    return sum;
}
static double cos(double x) { return sin(x + 1.5707963267948966); }
static double tan(double x) { return sin(x) / cos(x); }
static double atan(double x) {
    double pi = 3.141592653589793;
    int neg = 0, inv = 0;
    if (x < 0) { neg = 1; x = -x; }
    if (x > 1.0) { inv = 1; x = 1.0 / x; }
    x = x / (1.0 + sqrt(1.0 + x * x));
    x = x / (1.0 + sqrt(1.0 + x * x));
    double term = x, sum = x;
    for (int i = 1; i < 16; i++) {
        term *= -x * x;
        sum += term / (2.0 * i + 1.0);
    }
    sum *= 4.0;
    if (inv) sum = pi / 2.0 - sum;
    return neg ? -sum : sum;
}
static double atan2(double y, double x) {
    double pi = 3.141592653589793;
    if (x > 0) return atan(y / x);
    if (x < 0) return y >= 0 ? atan(y / x) + pi : atan(y / x) - pi;
    return y > 0 ? pi / 2.0 : (y < 0 ? -pi / 2.0 : 0.0);
}
static double asin(double x) { return atan2(x, sqrt(1.0 - x * x)); }
static double acos(double x) { return atan2(sqrt(1.0 - x * x), x); }
static double exp(double x) {
    double term = 1.0, sum = 1.0;
    for (int i = 1; i < 40; i++) { term *= x / i; sum += term; }
    return sum;
}
static double log(double x) {
    if (x <= 0) return -1e308;
    int k = 0;
    while (x > 1.5) { x /= 2.0; k++; }
    while (x < 0.75) { x *= 2.0; k--; }
    double y = (x - 1.0) / (x + 1.0);
    double term = y, sum = y;
    for (int i = 1; i < 24; i++) {
        term *= y * y;
        sum += term / (2.0 * i + 1.0);
    }
    return 2.0 * sum + k * 0.6931471805599453;
}
static double floor(double value) { return __builtin_floor(value); }
static double ceil(double value) { return __builtin_ceil(value); }
static double pow(double base, double exponent) {
    if (exponent == 0) return 1;
    if (exponent == (double)(int64_t)exponent) {
        int64_t n = (int64_t)exponent;
        double result = 1;
        double b = n < 0 ? 1 / base : base;
        if (n < 0) n = -n;
        while (n) { if (n & 1) result *= b; b *= b; n >>= 1; }
        return result;
    }
    return exp(exponent * log(base));
}
static long long strtoll(const char* s, char** end, int base) {
    (void)base;
    while (*s == ' ' || *s == '\t') s++;
    int sign = 1;
    if (*s == '-') { sign = -1; s++; }
    else if (*s == '+') s++;
    long long value = 0;
    while (*s >= '0' && *s <= '9') value = value * 10 + (*s++ - '0');
    if (end) *end = (char*)s;
    return sign * value;
}
static double strtod(const char* s, char** end) {
    while (*s == ' ' || *s == '\t') s++;
    int sign = 1;
    if (*s == '-') { sign = -1; s++; }
    else if (*s == '+') s++;
    double value = 0;
    while (*s >= '0' && *s <= '9') value = value * 10 + (*s++ - '0');
    if (*s == '.') {
        s++;
        double place = 0.1;
        while (*s >= '0' && *s <= '9') {
            value += (*s++ - '0') * place;
            place /= 10;
        }
    }
    if (end) *end = (char*)s;
    return sign * value;
}
static void qsort(void* base, size_t count, size_t size,
                  int (*compare)(const void*, const void*)) {
    unsigned char* data = (unsigned char*)base;
    unsigned char tmp[256];
    for (size_t i = 1; i < count; i++) {
        for (size_t j = i; j > 0; j--) {
            unsigned char* a = data + (j - 1) * size;
            unsigned char* b = data + j * size;
            if (compare(a, b) <= 0) break;
            memcpy(tmp, a, size);
            memcpy(a, b, size);
            memcpy(b, tmp, size);
        }
    }
}
static int blood_format_i64(char* buf, int64_t value) {
    if (value == 0) { buf[0] = '0'; return 1; }
    int len = 0;
    uint64_t v = value < 0 ? (uint64_t)(-value) : (uint64_t)value;
    char rev[24];
    int n = 0;
    while (v) { rev[n++] = (char)('0' + v % 10); v /= 10; }
    if (value < 0) buf[len++] = '-';
    while (n) buf[len++] = rev[--n];
    return len;
}
static int blood_format_f64(char* buf, double value) {
    if (value != value) { memcpy(buf, "nan", 3); return 3; }
    int len = 0;
    if (value < 0) { buf[len++] = '-'; value = -value; }
    int64_t whole = (int64_t)value;
    len += blood_format_i64(buf + len, whole);
    double frac = value - (double)whole;
    if (frac > 0.0000005) {
        buf[len++] = '.';
        for (int i = 0; i < 6; i++) {
            frac *= 10;
            int digit = (int)frac;
            buf[len++] = (char)('0' + digit);
            frac -= digit;
            if (frac < 0.0000005) break;
        }
        while (len > 0 && buf[len - 1] == '0') len--;
        if (len > 0 && buf[len - 1] == '.') len--;
    }
    return len;
}
static int blood_vformat(char* buf, size_t cap, const char* fmt, va_list args) {
    size_t len = 0;
    for (size_t i = 0; fmt[i]; i++) {
        if (fmt[i] != '%') {
            if (len + 1 < cap) buf[len] = fmt[i];
            len++;
            continue;
        }
        i++;
        if (fmt[i] == '%') {
            if (len + 1 < cap) buf[len] = '%';
            len++;
        } else if (fmt[i] == 's') {
            const char* s = va_arg(args, const char*);
            if (!s) s = "(null)";
            while (*s) {
                if (len + 1 < cap) buf[len] = *s;
                len++;
                s++;
            }
        } else if (fmt[i] == 'l' && fmt[i + 1] == 'l' && fmt[i + 2] == 'd') {
            char tmp[32];
            int n = blood_format_i64(tmp, va_arg(args, int64_t));
            for (int j = 0; j < n; j++) {
                if (len + 1 < cap) buf[len] = tmp[j];
                len++;
            }
            i += 2;
        } else if (fmt[i] == 'l' && fmt[i + 1] == 'l' && fmt[i + 2] == 'u') {
            char tmp[32];
            int n = blood_format_i64(tmp, (int64_t)va_arg(args, uint64_t));
            for (int j = 0; j < n; j++) {
                if (len + 1 < cap) buf[len] = tmp[j];
                len++;
            }
            i += 2;
        } else if (fmt[i] == 'u') {
            char tmp[32];
            int n = blood_format_i64(tmp, va_arg(args, unsigned int));
            for (int j = 0; j < n; j++) {
                if (len + 1 < cap) buf[len] = tmp[j];
                len++;
            }
        } else if (fmt[i] == 'd' || fmt[i] == 'i') {
            char tmp[32];
            int n = blood_format_i64(tmp, va_arg(args, int));
            for (int j = 0; j < n; j++) {
                if (len + 1 < cap) buf[len] = tmp[j];
                len++;
            }
        } else if (fmt[i] == 'g' || fmt[i] == 'f') {
            char tmp[64];
            int n = blood_format_f64(tmp, va_arg(args, double));
            for (int j = 0; j < n; j++) {
                if (len + 1 < cap) buf[len] = tmp[j];
                len++;
            }
        }
    }
    if (cap) buf[len < cap ? len : cap - 1] = '\0';
    return (int)len;
}
static int vsnprintf(char* buf, size_t cap, const char* fmt, va_list args) {
    return blood_vformat(buf, cap, fmt, args);
}
static int snprintf(char* buf, size_t cap, const char* fmt, ...) {
    va_list args;
    va_start(args, fmt);
    int result = blood_vformat(buf, cap, fmt, args);
    va_end(args);
    return result;
}
static int printf(const char* fmt, ...) {
    char buf[8192];
    va_list args;
    va_start(args, fmt);
    int len = blood_vformat(buf, sizeof(buf), fmt, args);
    va_end(args);
    if (len > (int)sizeof(buf) - 1) len = (int)sizeof(buf) - 1;
    blood_host_write(buf, len);
    return len;
}
static int fprintf(FILE* stream, const char* fmt, ...) {
    (void)stream;
    char buf[8192];
    va_list args;
    va_start(args, fmt);
    int len = blood_vformat(buf, sizeof(buf), fmt, args);
    va_end(args);
    if (len > (int)sizeof(buf) - 1) len = (int)sizeof(buf) - 1;
    blood_host_write(buf, len);
    return len;
}
'''

WASM_SHIM += r"""
static int puts(const char* s) {
    blood_host_write(s, (int)strlen(s));
    blood_host_write("\n", 1);
    return 0;
}
static int putchar(int c) {
    char ch = (char)c;
    blood_host_write(&ch, 1);
    return c;
}
"""
