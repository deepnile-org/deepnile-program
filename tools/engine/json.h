// The engine's JSON: one value type, a strict reader and a writer (docs/program-spec.md 4.2 and 24).
// Strict: UTF-8 in and out, \u escapes (surrogate pairs joined), no control characters inside strings, no trailing
// commas, a depth of at most 64, numbers as doubles. An object keeps its keys in the order they came.
#pragma once
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <utility>
#include <vector>

namespace dn {

struct J {
    enum T { Null, Bool, Num, Str, Arr, Obj } t = Null;
    bool b = false;
    double n = 0;
    std::string s;
    std::vector<J> a;
    std::vector<std::pair<std::string, J>> o;

    J() {}
    J(bool v) : t(Bool), b(v) {}
    J(int v) : t(Num), n(v) {}
    J(long long v) : t(Num), n((double)v) {}
    J(unsigned long long v) : t(Num), n((double)v) {}
    J(double v) : t(Num), n(v) {}
    J(const char* v) : t(Str), s(v) {}
    J(const std::string& v) : t(Str), s(v) {}
    J(const J*) = delete;   // P96: get() gives a pointer, which J(bool) would take silently (P91's slip): *p, never p
    J(J*) = delete;
    static J arr() { J j; j.t = Arr; return j; }
    static J obj() { J j; j.t = Obj; return j; }

    // program-spec 143.9: every string of the tree cleared in place, then the tree emptied; for a value that held an
    // invite's text or a code. (A string that grew while it was read left shorter copies in freed memory: not reached.)
    void wipe() {
        if (!s.empty()) { volatile char* p = &s[0]; for (size_t i = 0; i < s.size(); i++) p[i] = 0; }
        s.clear();
        for (auto& x : a) x.wipe();
        for (auto& kv : o) kv.second.wipe();
        a.clear(); o.clear(); t = Null; b = false; n = 0;
    }

    bool is_null() const { return t == Null; }
    bool is_obj() const { return t == Obj; }
    bool is_arr() const { return t == Arr; }
    bool is_str() const { return t == Str; }
    bool is_num() const { return t == Num; }
    bool is_bool() const { return t == Bool; }

    const J* get(const std::string& k) const {
        if (t != Obj) return nullptr;
        for (auto& kv : o) if (kv.first == k) return &kv.second;
        return nullptr;
    }
    J& set(const std::string& k, const J& v) {
        if (t != Obj) { *this = obj(); }
        for (auto& kv : o) if (kv.first == k) { kv.second = v; return kv.second; }
        o.emplace_back(k, v);
        return o.back().second;
    }
    void erase(const std::string& k) {
        for (size_t i = 0; i < o.size(); i++) if (o[i].first == k) { o.erase(o.begin() + i); return; }
    }
    J& push(const J& v) { if (t != Arr) { *this = arr(); } a.push_back(v); return a.back(); }

    std::string str(const std::string& k, const std::string& d = "") const { const J* v = get(k); return v && v->t == Str ? v->s : d; }
    double num(const std::string& k, double d = 0) const { const J* v = get(k); return v && v->t == Num ? v->n : d; }
    bool flag(const std::string& k, bool d = false) const { const J* v = get(k); return v && v->t == Bool ? v->b : d; }
};

// ---- writing
inline void put_utf8(std::string& out, uint32_t c) {
    if (c < 0x80) out += (char)c;
    else if (c < 0x800) { out += (char)(0xC0 | (c >> 6)); out += (char)(0x80 | (c & 0x3F)); }
    else if (c < 0x10000) { out += (char)(0xE0 | (c >> 12)); out += (char)(0x80 | ((c >> 6) & 0x3F)); out += (char)(0x80 | (c & 0x3F)); }
    else { out += (char)(0xF0 | (c >> 18)); out += (char)(0x80 | ((c >> 12) & 0x3F)); out += (char)(0x80 | ((c >> 6) & 0x3F)); out += (char)(0x80 | (c & 0x3F)); }
}

inline void dump_str(std::string& out, const std::string& s) {
    out += '"';
    for (unsigned char c : s) {
        switch (c) {
            case '"': out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case '\n': out += "\\n"; break;
            case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            case '\b': out += "\\b"; break;
            case '\f': out += "\\f"; break;
            default:
                if (c < 0x20) { char b[8]; snprintf(b, sizeof b, "\\u%04x", c); out += b; }
                else out += (char)c;
        }
    }
    out += '"';
}

inline void dump(std::string& out, const J& j) {
    switch (j.t) {
        case J::Null: out += "null"; break;
        case J::Bool: out += j.b ? "true" : "false"; break;
        case J::Num: {
            if (!std::isfinite(j.n)) { out += "null"; break; }
            double ip;
            if (std::modf(j.n, &ip) == 0 && std::fabs(j.n) < 9007199254740992.0) { char b[32]; snprintf(b, sizeof b, "%lld", (long long)j.n); out += b; }
            else { char b[40]; snprintf(b, sizeof b, "%.17g", j.n); out += b; }
            break;
        }
        case J::Str: dump_str(out, j.s); break;
        case J::Arr:
            out += '[';
            for (size_t i = 0; i < j.a.size(); i++) { if (i) out += ','; dump(out, j.a[i]); }
            out += ']';
            break;
        case J::Obj:
            out += '{';
            for (size_t i = 0; i < j.o.size(); i++) { if (i) out += ','; dump_str(out, j.o[i].first); out += ':'; dump(out, j.o[i].second); }
            out += '}';
            break;
    }
}

inline std::string dump(const J& j) { std::string s; dump(s, j); return s; }

// ---- reading
struct Reader {
    const char* p;
    const char* e;
    int depth = 0;
    std::string err;

    bool fail(const char* m) { if (err.empty()) err = m; return false; }
    void ws() { while (p < e && (*p == ' ' || *p == '\t' || *p == '\n' || *p == '\r')) p++; }

    bool hex4(uint32_t& v) {
        if (e - p < 4) return fail("a short \\u escape");
        v = 0;
        for (int i = 0; i < 4; i++) {
            char c = p[i]; v <<= 4;
            if (c >= '0' && c <= '9') v |= c - '0';
            else if (c >= 'a' && c <= 'f') v |= c - 'a' + 10;
            else if (c >= 'A' && c <= 'F') v |= c - 'A' + 10;
            else return fail("a bad \\u escape");
        }
        p += 4;
        return true;
    }

    // a UTF-8 sequence is checked as it is copied: no overlong form, no surrogate, nothing above U+10FFFF
    bool utf8(std::string& out) {
        unsigned char c = (unsigned char)*p;
        int n = c >= 0xF0 ? 3 : c >= 0xE0 ? 2 : c >= 0xC0 ? 1 : -1;
        if (n < 0 || c > 0xF4) return fail("bad UTF-8");
        if (e - p < n + 1) return fail("bad UTF-8");
        uint32_t cp = c & (0x3F >> n);
        for (int i = 1; i <= n; i++) {
            unsigned char d = (unsigned char)p[i];
            if ((d & 0xC0) != 0x80) return fail("bad UTF-8");
            cp = (cp << 6) | (d & 0x3F);
        }
        if ((n == 1 && cp < 0x80) || (n == 2 && cp < 0x800) || (n == 3 && cp < 0x10000) || cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF))
            return fail("bad UTF-8");
        out.append(p, p + n + 1);
        p += n + 1;
        return true;
    }

    bool string(std::string& out) {
        p++;  // the opening quote
        while (true) {
            if (p >= e) return fail("an unended string");
            unsigned char c = (unsigned char)*p;
            if (c == '"') { p++; return true; }
            if (c < 0x20) return fail("a control character in a string");
            if (c == '\\') {
                p++;
                if (p >= e) return fail("an unended escape");
                char x = *p++;
                switch (x) {
                    case '"': out += '"'; break;
                    case '\\': out += '\\'; break;
                    case '/': out += '/'; break;
                    case 'b': out += '\b'; break;
                    case 'f': out += '\f'; break;
                    case 'n': out += '\n'; break;
                    case 'r': out += '\r'; break;
                    case 't': out += '\t'; break;
                    case 'u': {
                        uint32_t v;
                        if (!hex4(v)) return false;
                        if (v >= 0xD800 && v <= 0xDBFF) {
                            uint32_t lo;
                            if (e - p < 2 || p[0] != '\\' || p[1] != 'u') return fail("a lone surrogate");
                            p += 2;
                            if (!hex4(lo)) return false;
                            if (lo < 0xDC00 || lo > 0xDFFF) return fail("a lone surrogate");
                            v = 0x10000 + ((v - 0xD800) << 10) + (lo - 0xDC00);
                        } else if (v >= 0xDC00 && v <= 0xDFFF) return fail("a lone surrogate");
                        put_utf8(out, v);
                        break;
                    }
                    default: return fail("a bad escape");
                }
            } else if (c < 0x80) { out += (char)c; p++; }
            else if (!utf8(out)) return false;
        }
    }

    bool number(J& j) {
        const char* s = p;
        if (p < e && *p == '-') p++;
        if (p >= e) return fail("a bad number");
        if (*p == '0') p++;
        else if (*p >= '1' && *p <= '9') { while (p < e && *p >= '0' && *p <= '9') p++; }
        else return fail("a bad number");
        if (p < e && *p == '.') { p++; if (p >= e || *p < '0' || *p > '9') return fail("a bad number"); while (p < e && *p >= '0' && *p <= '9') p++; }
        if (p < e && (*p == 'e' || *p == 'E')) {
            p++;
            if (p < e && (*p == '+' || *p == '-')) p++;
            if (p >= e || *p < '0' || *p > '9') return fail("a bad number");
            while (p < e && *p >= '0' && *p <= '9') p++;
        }
        std::string t(s, p);
        j.t = J::Num;
        j.n = strtod(t.c_str(), nullptr);
        if (!std::isfinite(j.n)) return fail("a number out of range");
        return true;
    }

    bool lit(const char* w, J& j, J::T t, bool b) {
        size_t n = strlen(w);
        if ((size_t)(e - p) < n || memcmp(p, w, n) != 0) return fail("an unknown word");
        p += n; j.t = t; j.b = b;
        return true;
    }

    bool value(J& j) {
        ws();
        if (p >= e) return fail("nothing where a value was due");
        char c = *p;
        if (c == '{') {
            if (++depth > 64) return fail("nested too deep");
            j = J::obj(); p++; ws();
            if (p < e && *p == '}') { p++; depth--; return true; }
            while (true) {
                ws();
                if (p >= e || *p != '"') return fail("a key must be a string");
                std::string k;
                if (!string(k)) return false;
                ws();
                if (p >= e || *p != ':') return fail("a colon was due");
                p++;
                J v;
                if (!value(v)) return false;
                bool dup = false;
                for (auto& kv : j.o) if (kv.first == k) { kv.second = v; dup = true; break; }
                if (!dup) j.o.emplace_back(std::move(k), std::move(v));
                ws();
                if (p < e && *p == ',') { p++; continue; }
                if (p < e && *p == '}') { p++; depth--; return true; }
                return fail("a comma or a closing brace was due");
            }
        }
        if (c == '[') {
            if (++depth > 64) return fail("nested too deep");
            j = J::arr(); p++; ws();
            if (p < e && *p == ']') { p++; depth--; return true; }
            while (true) {
                J v;
                if (!value(v)) return false;
                j.a.push_back(std::move(v));
                ws();
                if (p < e && *p == ',') { p++; continue; }
                if (p < e && *p == ']') { p++; depth--; return true; }
                return fail("a comma or a closing bracket was due");
            }
        }
        if (c == '"') { j.t = J::Str; return string(j.s); }
        if (c == 't') return lit("true", j, J::Bool, true);
        if (c == 'f') return lit("false", j, J::Bool, false);
        if (c == 'n') return lit("null", j, J::Null, false);
        return number(j);
    }
};

// Reads one whole value; anything after it but white space is an error.
inline bool parse(const std::string& text, J& out, std::string* err = nullptr) {
    Reader r{text.data(), text.data() + text.size(), 0, {}};
    J j;
    bool ok = r.value(j);
    if (ok) { r.ws(); if (r.p != r.e) ok = r.fail("something after the value"); }
    if (!ok) { if (err) *err = r.err; return false; }
    out = std::move(j);
    return true;
}

}  // namespace dn
