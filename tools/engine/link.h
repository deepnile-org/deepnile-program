// The program's links from outside. The invite link of Friends (docs/program-spec.md 137 and 140), in its two forms:
//   deepnile://friend/<nine digits>                       the code a person could read aloud (133.2), written as an address
//   deepnile://friend/k<120 base32 characters>            the keyed invite (directory-spec 3b.12): 121 characters of text
//   deepnile://credits/<40 hexadecimal characters>        an owner's address for the Credits place (142)
// The one reader of them, compiled as it is into the engine (friend.invite makes the link, friend.link reads one) and
// into the three frames (an address the system hands to the program). Plain C++: no system call, no allocation but
// the strings'.
//
// A link carries the code or the invite's text and nothing else. No query, no fragment, no second path part, no percent
// form, no separator: one spelling, so nothing rides along and two programs can never read one link two ways. The
// scheme and the word "friend" are taken in any ASCII case (RFC 3986 says both are case-insensitive, and a phone's
// keyboard or a mail program may write "Deepnile://"); an invite's text is taken in upper case too and given in lower
// (3b.12: "a reader takes upper case as lower and nothing else"). The link the program makes is all lower case.
//
// The two forms can never be confused: a code is nine digits; an invite's text begins with a letter, is 121 long, and
// base32 holds no 0, 1, 8 or 9.
//
// An invite's text is a secret until it is used (140.6): nothing here logs, and the callers wipe what they held.
// What this reader checks of an invite: its length, its alphabet and its first byte (the form, 1). Its last six bytes
// (a check against a text cut or changed on its way, a hash) are the node's to verify: the frames link no hash.
#pragma once
#include <string>

namespace dnlink {

static const size_t CODE_DIGITS = 9;
static const size_t INVITE_CHARS = 121;      // 'k' and 120 base32 characters: 75 bytes
static const size_t INVITE_BYTES = 75;
static const size_t MAX_BYTES = 139;         // strlen("deepnile://friend/") + 121: an address longer than this is never read (LK-I6, LK-I13)

inline bool starts_nocase(const std::string& s, const char* want) {
    size_t i = 0;
    for (; want[i]; i++) {
        if (i >= s.size()) return false;
        char c = s[i];
        if (c >= 'A' && c <= 'Z') c = (char)(c - 'A' + 'a');
        if (c != want[i]) return false;
    }
    return true;
}
inline void wipe(std::string& s) {           // a code or an invite is not left in freed memory
    volatile char* p = s.empty() ? nullptr : &s[0];
    for (size_t i = 0; i < s.size(); i++) p[i] = 0;
    s.clear();
}
inline bool nine_digits(const std::string& s) {
    if (s.size() != CODE_DIGITS) return false;
    for (char c : s) if (c < '0' || c > '9') return false;
    return true;
}

// An invite's text read into its 75 bytes; false when it is not 'k' (or 'K') and 120 characters of RFC 4648's base32
// alphabet in either case, or its first byte is not the form 1.
inline bool invite_bytes(const std::string& s, unsigned char out[INVITE_BYTES]) {
    if (s.size() != INVITE_CHARS || (s[0] != 'k' && s[0] != 'K')) return false;
    unsigned acc = 0; int bits = 0; size_t n = 0;
    for (size_t i = 1; i < INVITE_CHARS; i++) {
        char c = s[i]; int v;
        if (c >= 'a' && c <= 'z') v = c - 'a';
        else if (c >= 'A' && c <= 'Z') v = c - 'A';
        else if (c >= '2' && c <= '7') v = c - '2' + 26;
        else { for (size_t k = 0; k < INVITE_BYTES; k++) out[k] = 0; return false; }
        acc = ((acc << 5) | (unsigned)v) & 0xFFFu; bits += 5;
        if (bits >= 8) { bits -= 8; out[n++] = (unsigned char)((acc >> bits) & 0xFFu); }
    }
    if (n != INVITE_BYTES || out[0] != 1) { for (size_t k = 0; k < INVITE_BYTES; k++) out[k] = 0; return false; }
    return true;
}
// The text of an invite as the program keeps it (lower case), or false. ENDS, when asked: the time it ends, seconds
// since 1970 by the clock of the home that made it (bytes 65 to 68, little-endian).
inline bool invite_text(const std::string& s, std::string& text, unsigned long long* ends = nullptr) {
    text.clear();
    unsigned char b[INVITE_BYTES];
    if (!invite_bytes(s, b)) return false;
    if (ends) *ends = (unsigned long long)b[65] | ((unsigned long long)b[66] << 8) | ((unsigned long long)b[67] << 16) | ((unsigned long long)b[68] << 24);
    { volatile unsigned char* p = b; for (size_t k = 0; k < INVITE_BYTES; k++) p[k] = 0; }
    text = s;
    for (char& c : text) if (c >= 'A' && c <= 'Z') c = (char)(c - 'A' + 'a');
    return true;
}
inline bool invite_ok(const std::string& s) { std::string t; bool ok = invite_text(s, t); wipe(t); return ok; }

// Reads a friend's link. nullptr: it is one, and exactly one of CODE (its nine digits) and INVITE (its 121
// characters, lower case) is filled. Else why not, one fixed word (never a part of the address): "long" (past 139
// bytes), "form" (a space, a control byte or a byte past ASCII), "scheme" (not deepnile:), "kind" (not
// deepnile://friend), "code" (a friend's link whose part after the slash is neither nine digits nor an invite's text,
// or has anything after it).
inline const char* friend_parse(const std::string& s, std::string& code, std::string& invite) {
    code.clear(); invite.clear();
    if (s.size() > MAX_BYTES) return "long";
    for (unsigned char c : s) if (c < 0x21 || c > 0x7e) return "form";
    if (!starts_nocase(s, "deepnile:")) return "scheme";
    if (!starts_nocase(s, "deepnile://friend")) return "kind";
    const size_t host_end = 17;              // strlen("deepnile://friend")
    if (s.size() > host_end && s[host_end] != '/' && s[host_end] != '?' && s[host_end] != '#') return "kind";   // deepnile://friends, deepnile://friend.x, deepnile://friend:1, deepnile://friend@x
    if (s.size() <= host_end || s[host_end] != '/') return "code";
    std::string d = s.substr(host_end + 1);
    if (nine_digits(d)) { code.swap(d); return nullptr; }
    bool ok = invite_text(d, invite);
    wipe(d);
    return ok ? nullptr : "code";
}
// The link of a code; empty unless the code is nine digits.
inline std::string friend_make(const std::string& code) { return nine_digits(code) ? "deepnile://friend/" + code : std::string(); }
// The link of an invite's text; empty unless the text is one.
inline std::string invite_make(const std::string& text) { std::string t; if (!invite_text(text, t)) return std::string(); std::string l = "deepnile://friend/" + t; wipe(t); return l; }

// The link of an owner's address in the Credits place (program-spec 142): deepnile://credits/<40 hexadecimal characters>.
// It carries the address and nothing else: no amount, no name, no query. The reader checks its form alone (40
// characters of 0-9, a-f in either case, given in lower); whether the address checks is the node's to say, at Review,
// as for a typed one (138.11). A link never drafts and never sends: it fills the address's field (AL-I1).
static const size_t ADDRESS_CHARS = 40;
inline bool address_text(const std::string& s, std::string& out) {
    out.clear();
    if (s.size() != ADDRESS_CHARS) return false;
    for (char c : s) if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F'))) return false;
    out = s;
    for (char& c : out) if (c >= 'A' && c <= 'F') c = (char)(c - 'A' + 'a');
    return true;
}
// Reads an address link. nullptr: it is one and ADDRESS holds its 40 characters, lower case. Else one fixed word:
// "long", "form", "scheme" as friend_parse's; "kind" (not deepnile://credits); "address" (a credits link whose part
// after the slash is not exactly 40 hexadecimal characters and the end).
inline const char* credits_parse(const std::string& s, std::string& address) {
    address.clear();
    if (s.size() > MAX_BYTES) return "long";
    for (unsigned char c : s) if (c < 0x21 || c > 0x7e) return "form";
    if (!starts_nocase(s, "deepnile:")) return "scheme";
    if (!starts_nocase(s, "deepnile://credits")) return "kind";
    const size_t host_end = 18;              // strlen("deepnile://credits")
    if (s.size() > host_end && s[host_end] != '/' && s[host_end] != '?' && s[host_end] != '#') return "kind";
    if (s.size() <= host_end || s[host_end] != '/') return "address";
    return address_text(s.substr(host_end + 1), address) ? nullptr : "address";
}
// The link of an address; empty unless it is 40 hexadecimal characters.
inline std::string credits_make(const std::string& address) { std::string a; return address_text(address, a) ? "deepnile://credits/" + a : std::string(); }

// What a frame does with an address the system handed it (137.4, 140.5): FRIEND, the code goes to the page's field;
// INVITE, the invite's text goes to the page, which asks for a name and a press (LK-I10); FRIEND_BAD, a friend's link
// that is not whole, the page says so and nothing is kept; DROP, anything else, dropped and logged without its content
// (the pages' own deepnile://app/ among them: LK-I3).
enum Outside { FRIEND = 0, FRIEND_BAD = 1, DROP = 2, INVITE = 3, CREDITS = 4, CREDITS_BAD = 5 };
inline Outside outside(const std::string& address, std::string& code, std::string& invite, const char** why = nullptr) {
    const char* w = friend_parse(address, code, invite);
    if (why) *why = w;
    if (!w) return code.empty() ? INVITE : FRIEND;
    return w[0] == 'c' ? FRIEND_BAD : DROP;   // "code" alone
}
// The same with the address link beside the friend's two (142.4): CREDITS, the 40 characters go to the page's address
// field; CREDITS_BAD, a credits link that is not whole. The three kinds never read as each other: exactly one of CODE,
// INVITE and TO is filled, or none.
inline Outside outside(const std::string& address, std::string& code, std::string& invite, std::string& to, const char** why = nullptr) {
    to.clear();
    const char* w = nullptr;
    Outside o = outside(address, code, invite, &w);
    if (o == DROP && w && w[0] == 'k') {      // "kind": not a friend's link; an address link, or nothing of ours
        const char* w2 = credits_parse(address, to);
        if (!w2) { if (why) *why = nullptr; return CREDITS; }
        if (w2[0] == 'a') { if (why) *why = w2; return CREDITS_BAD; }
    }
    if (why) *why = w;
    return o;
}

// The cases, for each program's own selftest: nullptr when every one holds, else the first that does not.
inline const char* selftest_fail() {
    std::string c, v;
    auto why = [&](const std::string& s) { const char* w = friend_parse(s, c, v); return std::string(w ? w : ""); };
    if (why("deepnile://friend/428913705") != "" || c != "428913705" || !v.empty()) return "a friend's link gives its nine digits";
    if (why("DeepNile://Friend/000000000") != "" || c != "000000000") return "the scheme and the word friend in any case";
    if (friend_make("428913705") != "deepnile://friend/428913705" || !friend_make("42891370").empty() || !friend_make("42891370a").empty()) return "the link of a code, and none of a code that is not nine digits";
    if (why("deepnile://friend/42891370") != "code" || why("deepnile://friend/4289137055") != "code" || !c.empty()) return "eight digits and ten are refused, and no code is given";
    if (why("deepnile://friend/428 913 705") != "form" || why("deepnile://friend/428-913-705") != "code" || why("deepnile://friend/42891370x") != "code") return "a space, a mark or a letter among the digits is refused";
    if (why("deepnile://friend/428913705/") != "code" || why("deepnile://friend/428913705?a=1") != "code" || why("deepnile://friend/428913705#x") != "code") return "anything after the digits is refused";
    if (why("deepnile://friend/%34%32%38913705") != "code" || why("deepnile://friend/\xd9\xa4\xd9\xa2\xd9\xa8" "913705") != "form") return "a percent form and digits of another script are refused";
    if (why("deepnile://friend") != "code" || why("deepnile://friend/") != "code" || why("deepnile://friend?428913705") != "code") return "a friend's link with no code is refused as its code";
    if (why("deepnile://app/main/index.html") != "kind" || why("deepnile://app/") != "kind" || why("deepnile://friends/428913705") != "kind") return "the pages' own address and another word are refused";
    if (why("deepnile://friend.example/428913705") != "kind" || why("deepnile://friend:80/428913705") != "kind" || why("deepnile://friend@app/428913705") != "kind" || why("deepnile://x@friend/428913705") != "kind") return "a longer host, a port and a user part are refused";
    if (why("deepnile:friend/428913705") != "kind" || why("deepnile:/friend/428913705") != "kind" || why("deepnile:///friend/428913705") != "kind") return "the two slashes and no more";
    if (why("https://friend/428913705") != "scheme" || why("deepnilex://friend/428913705") != "scheme" || why("") != "scheme" || why(" deepnile://friend/428913705") != "form") return "another scheme, nothing, and a space before it are refused";
    if (why("deepnile://friend/428913705" + std::string(113, '0')) != "long" || why(std::string(140, 'a')) != "long" || why(std::string(139, 'a')) != "scheme" || why("deepnile://friend/428913705" + std::string(112, '0')) != "code") return "an address past 139 bytes is refused before it is read";
    {
        std::string nul("deepnile://friend/428913705", 27); nul += '\0';
        if (why(nul) != "form") return "a NUL byte is refused";
    }
    // 140: an invite's text. A made-up one (no home ever made it): the form byte 1, 64 bytes of 0x5a, the end
    // 0x12345678, six bytes of 0xa5; written out by hand from RFC 4648's alphabet, so the reader is not checked by itself.
    // 75 bytes are 15 groups of 5 bytes, each 8 characters: 01 5a 5a 5a 5a = "afnfuws2", 5a x5 = "ljnfuws2" (twelve times),
    // 78 56 34 12 a5 = "pbldievf", a5 x5 = "uws2ljnf".
    std::string T = "kafnfuws2";
    for (int i = 0; i < 12; i++) T += "ljnfuws2";
    T += "pbldievf"; T += "uws2ljnf";
    unsigned long long ends = 0; std::string t;
    if (T.size() != INVITE_CHARS || !invite_text(T, t, &ends) || t != T || ends != 0x12345678ull) return "an invite's text is read, and the time it ends";
    std::string U = T; for (char& ch : U) if (ch >= 'a' && ch <= 'z') ch = (char)(ch - 'a' + 'A');
    if (!invite_text(U, t) || t != T) return "an invite's text in upper case is taken and given in lower";
    if (why("deepnile://friend/" + T) != "" || v != T || !c.empty() || why("DEEPNILE://FRIEND/" + U) != "" || v != T) return "a keyed link gives its 121 characters and no code";
    if (invite_make(T) != "deepnile://friend/" + T || invite_make(T).size() != MAX_BYTES || !invite_make(T.substr(1)).empty() || !invite_make("428913705").empty()) return "the link of an invite is 139 bytes, and none of a text that is not one";
    {
        std::string a = T; a[5] = '1';       // a character outside base32
        std::string b = T; b[0] = 'j';       // another first letter
        std::string d = T; d[2] = 'a';       // the form byte 0
        std::string f = T; f[2] = 'r';       // another form byte
        if (invite_ok(a) || invite_ok(b) || invite_ok(d) || invite_ok(f) || invite_ok(T.substr(0, 120)) || invite_ok(T + "a") || invite_ok("") || !invite_ok(T)) return "an invite's text of another length, letter, alphabet or form is refused";
        if (why("deepnile://friend/" + a) != "code" || why("deepnile://friend/" + T.substr(0, 120)) != "code" || why("deepnile://friend/" + d) != "code" || !v.empty() || !c.empty()) return "a keyed link that is not whole is refused as its code, and nothing is given";
        if (why("deepnile://friend/" + T + "/") != "long" || why("deepnile://friend/" + T.substr(0, 120) + "/") != "code" || why("deepnile://friend/" + T.substr(0, 119) + "?a") != "code") return "anything after an invite's text is refused";
    }
    std::string k, kv; const char* w = nullptr;
    if (outside("deepnile://friend/428913705", k, kv, &w) != FRIEND || k != "428913705" || !kv.empty() || w) return "from outside: a friend's link";
    if (outside("deepnile://friend/" + T, k, kv, &w) != INVITE || kv != T || !k.empty() || w) return "from outside: a keyed link";
    if (outside("deepnile://friend/4289", k, kv, &w) != FRIEND_BAD || !k.empty() || !kv.empty()) return "from outside: a friend's link that is not whole";
    if (outside("deepnile://app/main/index.html", k, kv) != DROP || outside("deepnile://settings", k, kv) != DROP || outside("file:///etc/passwd", k, kv) != DROP || outside("--engine", k, kv) != DROP || !k.empty() || !kv.empty()) return "from outside: everything else dropped";
    // 142: the address link.
    {
        const std::string A = "0123456789abcdef0123456789abcdef01234567";
        std::string AU = A; for (char& ch : AU) if (ch >= 'a' && ch <= 'f') ch = (char)(ch - 'a' + 'A');
        std::string a;
        auto cw = [&](const std::string& s) { const char* x = credits_parse(s, a); return std::string(x ? x : ""); };
        if (cw("deepnile://credits/" + A) != "" || a != A || cw("DeepNile://Credits/" + AU) != "" || a != A) return "an address link gives its 40 characters, lower case";
        if (credits_make(A) != "deepnile://credits/" + A || credits_make(AU) != "deepnile://credits/" + A || !credits_make(A.substr(1)).empty() || !credits_make(A + "0").empty() || !credits_make(A.substr(0, 39) + "g").empty()) return "the link of an address, and none of a text that is not one";
        if (cw("deepnile://credits/" + A.substr(1)) != "address" || cw("deepnile://credits/" + A + "0") != "address" || cw("deepnile://credits/" + A.substr(0, 39) + "g") != "address" || !a.empty()) return "39 characters, 41 and a letter past f are refused, and no address is given";
        if (cw("deepnile://credits/" + A + "/") != "address" || cw("deepnile://credits/" + A + "?n=5") != "address" || cw("deepnile://credits/" + A + "#x") != "address" || cw("deepnile://credits/" + A + "/5000") != "address") return "anything after the address is refused: a link carries no amount";
        if (cw("deepnile://credits") != "address" || cw("deepnile://credits/") != "address" || cw("deepnile://credits?" + A) != "address") return "a credits link with no address is refused as its address";
        if (cw("deepnile://credit/" + A) != "kind" || cw("deepnile://creditsx/" + A) != "kind" || cw("deepnile://credits:1/" + A) != "kind" || cw("deepnile://x@credits/" + A) != "kind" || cw("deepnile://friend/428913705") != "kind" || cw("deepnile://app/") != "kind") return "another word, a port and a user part are not a credits link";
        if (cw("https://credits/" + A) != "scheme" || cw("deepnile://credits/" + A.substr(0, 20) + " " + A.substr(20)) != "form" || cw("deepnile://credits/" + std::string(121, '0')) != "long") return "another scheme, a space and a long address are refused";
        if (why("deepnile://credits/" + A) != "kind" || !c.empty() || !v.empty()) return "an address link is never read as a friend's link";
        std::string k2, kv2, to; const char* w3 = nullptr;
        if (outside("deepnile://credits/" + AU, k2, kv2, to, &w3) != CREDITS || to != A || !k2.empty() || !kv2.empty() || w3) return "from outside: an address link";
        if (outside("deepnile://credits/" + A.substr(2), k2, kv2, to, &w3) != CREDITS_BAD || !to.empty() || !w3 || std::string(w3) != "address") return "from outside: an address link that is not whole";
        if (outside("deepnile://friend/428913705", k2, kv2, to, &w3) != FRIEND || k2 != "428913705" || !to.empty()) return "from outside, with the address's reader beside: a friend's link still";
        if (outside("deepnile://friend/" + T, k2, kv2, to, &w3) != INVITE || kv2 != T || !to.empty()) return "from outside, with the address's reader beside: a keyed link still";
        if (outside("deepnile://friend/4289", k2, kv2, to, &w3) != FRIEND_BAD || outside("deepnile://app/main/index.html", k2, kv2, to, &w3) != DROP || outside("deepnile://credit/" + A, k2, kv2, to, &w3) != DROP || outside("file:///etc/passwd", k2, kv2, to, &w3) != DROP || !to.empty()) return "from outside, with the address's reader beside: the rest as before";
        if (outside("deepnile://credits/" + A, k2, kv2) != DROP) return "the older reader drops an address link";
        wipe(kv2);
    }
    wipe(T); wipe(U); wipe(t); wipe(v); wipe(kv);
    return nullptr;
}

}  // namespace dnlink
