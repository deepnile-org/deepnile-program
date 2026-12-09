// The one line a per-user install keeps in the user's own mimeapps.list (docs/program-spec.md 137.4 on Linux; round
// P145), as text in and text out: nothing here opens a file, so any compiler checks it (test/mimeapps_check.cpp).
//
// The file is the XDG "MIME applications associations" file, $XDG_CONFIG_HOME/mimeapps.list. GLib, KDE and xdg-open
// read it with no cache, so a desktop without update-desktop-database still learns that deepnile: addresses open
// DeepNile. It is shared with every program the user has, so the rules are narrow:
//   - only the key x-scheme-handler/deepnile in [Default Applications] is ever written, changed or taken out;
//   - every other line, comment and section stays byte for byte, with its own line ending;
//   - a file GLib's own reader would refuse (a line that is not blank, a comment, a [group] or key=value; a key before
//     any group; bytes that are not UTF-8; a NUL) is refused here too and left as it is;
//   - a handler the user already set for the scheme is the user's choice and is kept (OTHER); so is the user's own
//     removal of DeepNile from the scheme in [Removed Associations] (REMOVED).
// The caller (the frame's install.inc) reads and writes the file and holds the refusals that are about the file itself
// (a link, its size, its owner).
#pragma once
#include <cstddef>
#include <string>
#include <vector>

namespace dnmime {

static const char* const KEY = "x-scheme-handler/deepnile";
static const char* const ID = "org.deepnile.DeepNile.link.desktop";       // the entry the install writes beside the program's own
static const char* const GROUP = "Default Applications";
static const char* const GROUP_REMOVED = "Removed Associations";
static const size_t MAX_BYTES = 1u << 20;                                  // such a file is a few KB; past 1 MiB it is not one

// strict UTF-8: no overlong form, no surrogate, nothing past U+10FFFF, and no NUL (a key file is text)
inline bool utf8_ok(const std::string& s) {
    size_t i = 0, n = s.size();
    while (i < n) {
        unsigned char c = (unsigned char)s[i];
        if (c == 0) return false;
        if (c < 0x80) { i++; continue; }
        int more; unsigned long cp, least;
        if (c >= 0xC2 && c <= 0xDF) { more = 1; cp = c & 0x1Fu; least = 0x80; }
        else if (c >= 0xE0 && c <= 0xEF) { more = 2; cp = c & 0x0Fu; least = 0x800; }
        else if (c >= 0xF0 && c <= 0xF4) { more = 3; cp = c & 0x07u; least = 0x10000; }
        else return false;
        if (i + (size_t)more >= n) return false;            // cut short
        for (int k = 1; k <= more; k++) {
            unsigned char d = (unsigned char)s[i + (size_t)k];
            if ((d & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (d & 0x3Fu);
        }
        if (cp < least || cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        i += (size_t)more + 1;
    }
    return true;
}

inline bool is_space(char c) { return c == ' ' || c == '\t' || c == '\r' || c == '\v' || c == '\f' || c == '\n'; }   // g_ascii_isspace
inline std::string trimmed(const std::string& s) {
    size_t a = 0, b = s.size();
    while (a < b && is_space(s[a])) a++;
    while (b > a && is_space(s[b - 1])) b--;
    return s.substr(a, b - a);
}

enum Kind { BLANK, COMMENT, HEADER, PAIR };
struct Line {
    std::string body, eol;      // the line as it stands, and its ending ("\n", "\r\n", or "" on a last line with none)
    Kind kind = BLANK;
    std::string name;           // a group's name, or a key
    std::string group;          // the group a key lies in
    size_t value_at = 0;        // a key's value begins here in body (after the '=' and the blanks that follow it)
    bool gone = false;          // taken out by this change
};

// the value's desktop ids, in order: split at ';', each trimmed, the empty ones dropped
inline std::vector<std::string> ids_of(const Line& l) {
    std::vector<std::string> out;
    std::string v = l.body.substr(l.value_at), one;
    for (size_t i = 0; i <= v.size(); i++) {
        if (i == v.size() || v[i] == ';') { one = trimmed(one); if (!one.empty()) out.push_back(one); one.clear(); }
        else one += v[i];
    }
    return out;
}
inline bool holds(const std::vector<std::string>& ids, const std::string& id) {
    for (const std::string& x : ids) if (x == id) return true;
    return false;
}

// The file as its lines, read as GLib's key file reader reads one. false: not of the form (bad_line counts from 1; 0
// when the bytes are not UTF-8 or the text is past MAX_BYTES).
inline bool parse(const std::string& in, std::vector<Line>& lines, std::string& eol, int& bad_line) {
    lines.clear(); eol.clear(); bad_line = 0;
    if (in.size() > MAX_BYTES || !utf8_ok(in)) return false;
    std::string group; bool in_group = false;
    size_t at = 0; int no = 0;
    while (at < in.size()) {
        size_t nl = in.find('\n', at);
        Line l;
        if (nl == std::string::npos) { l.body = in.substr(at); at = in.size(); }
        else {
            bool cr = nl > at && in[nl - 1] == '\r';
            l.body = in.substr(at, nl - at - (cr ? 1 : 0));
            l.eol = cr ? "\r\n" : "\n";
            at = nl + 1;
            if (eol.empty()) eol = l.eol;       // the file's own ending is its first one
        }
        no++;
        std::string t = trimmed(l.body);
        if (t.empty()) l.kind = BLANK;
        else if (t[0] == '#') l.kind = COMMENT;
        else if (t[0] == '[') {
            if (t.size() < 3 || t.back() != ']') { bad_line = no; return false; }
            std::string name = t.substr(1, t.size() - 2);
            for (char c : name) if (c == '[' || c == ']' || (unsigned char)c < 0x20) { bad_line = no; return false; }
            l.kind = HEADER; l.name = name; group = name; in_group = true;
        } else {
            size_t eq = l.body.find('=');
            std::string key = eq == std::string::npos ? std::string() : trimmed(l.body.substr(0, eq));
            if (key.empty() || !in_group) { bad_line = no; return false; }      // no '=', no key, or a key before any group
            l.kind = PAIR; l.name = key; l.group = group;
            size_t v = eq + 1;
            while (v < l.body.size() && is_space(l.body[v])) v++;
            l.value_at = v;
        }
        lines.push_back(l);
    }
    if (eol.empty()) eol = "\n";
    return true;
}
inline std::string joined(const std::vector<Line>& lines) {
    std::string out;
    for (const Line& l : lines) if (!l.gone) { out += l.body; out += l.eol; }
    return out;
}
inline std::string our_line() { return std::string(KEY) + "=" + ID + ";"; }
// what a fresh file is: the one group and our one key. The removal knows a file of its own by exactly these bytes less
// the key's line
inline std::string fresh_text() { return std::string("[") + GROUP + "]\n" + our_line() + "\n"; }
inline std::string fresh_header() { return std::string("[") + GROUP + "]\n"; }

enum class Add {
    CHANGED,    // out is the new text: write it
    ALREADY,    // the key names DeepNile already: nothing to write
    OTHER,      // the key names another program and not DeepNile: the user's choice, kept
    REMOVED,    // [Removed Associations] takes DeepNile off the scheme: the user's choice, kept
    BAD         // not of the form (bad_line), not UTF-8 or too large: left as it is
};
// The install's change. An empty text (no file, or an empty one) gives the fresh file.
inline Add add(const std::string& in, std::string& out, int& bad_line) {
    std::vector<Line> lines; std::string eol;
    out = in;
    if (!parse(in, lines, eol, bad_line)) return Add::BAD;
    int key_at = -1, head_at = -1, last_pair = -1;      // the key's last line (the one a reader keeps); the first group of ours; its last key
    bool in_first = false;
    for (size_t i = 0; i < lines.size(); i++) {
        const Line& l = lines[i];
        if (l.kind == HEADER) {
            in_first = false;
            if (l.name == GROUP && head_at < 0) { head_at = (int)i; in_first = true; }
        } else if (l.kind == PAIR) {
            if (in_first) last_pair = (int)i;
            if (l.name == KEY && l.group == GROUP) key_at = (int)i;
            if (l.name == KEY && l.group == GROUP_REMOVED && holds(ids_of(l), ID)) return Add::REMOVED;
        }
    }
    if (key_at >= 0) {
        std::vector<std::string> ids = ids_of(lines[(size_t)key_at]);
        if (holds(ids, ID)) return Add::ALREADY;
        if (!ids.empty()) return Add::OTHER;
        lines[(size_t)key_at].body = our_line();           // the key with no program at all: ours is written in its line
        out = joined(lines);
        return Add::CHANGED;
    }
    Line mine; mine.body = our_line(); mine.eol = eol; mine.kind = PAIR;
    if (head_at >= 0) {                                    // after the group's last key, or right under its header
        size_t after = (size_t)(last_pair >= 0 ? last_pair : head_at);
        if (lines[after].eol.empty()) lines[after].eol = eol;   // a last line with no ending gets one, so ours is a line of its own
        lines.insert(lines.begin() + (std::ptrdiff_t)after + 1, mine);
    } else {                                               // no such group: it is added at the end
        if (!lines.empty() && lines.back().eol.empty()) lines.back().eol = eol;
        Line head; head.body = std::string("[") + GROUP + "]"; head.eol = eol; head.kind = HEADER;
        lines.push_back(head);
        lines.push_back(mine);
    }
    out = joined(lines);
    return Add::CHANGED;
}

enum class Drop {
    CHANGED,    // out is the new text: write it
    OURS_ALONE, // what is left is the header of a fresh file and nothing else: the file was the install's own, remove it
    NOT_THERE,  // the key does not name DeepNile: nothing to write
    BAD         // not of the form (bad_line), not UTF-8 or too large: left as it is
};
// The removal's change: DeepNile is taken out of the key wherever [Default Applications] holds it; a key left with no
// program goes with its line; other programs in the key stay, in their order. A group's header is never taken out of a
// file that holds anything else (it may be the user's, and an empty group is a valid one).
inline Drop drop(const std::string& in, std::string& out, int& bad_line) {
    std::vector<Line> lines; std::string eol;
    out = in;
    if (!parse(in, lines, eol, bad_line)) return Drop::BAD;
    bool changed = false;
    for (Line& l : lines) {
        if (l.kind != PAIR || l.name != KEY || l.group != GROUP) continue;
        std::vector<std::string> ids = ids_of(l), rest;
        if (!holds(ids, ID)) continue;
        for (const std::string& x : ids) if (x != ID) rest.push_back(x);
        changed = true;
        if (rest.empty()) { l.gone = true; continue; }
        std::string v = trimmed(l.body.substr(l.value_at)), again = l.body.substr(0, l.value_at);
        bool closed = !v.empty() && v.back() == ';';        // the line's own way of ending its list is kept
        for (size_t i = 0; i < rest.size(); i++) { again += rest[i]; if (i + 1 < rest.size() || closed) again += ';'; }
        l.body = again;
    }
    if (!changed) return Drop::NOT_THERE;
    out = joined(lines);
    return out == fresh_header() ? Drop::OURS_ALONE : Drop::CHANGED;
}

}   // namespace dnmime
