// The friend's invite link (docs/program-spec.md 137): deepnile://friend/<nine digits>. The one reader of that form,
// compiled as it is into the engine (friend.invite makes the link, friend.link reads one) and into the three frames (an
// address the system hands to the program). Plain C++: no system call, no allocation but the strings'.
//
// The link carries the friend's code and nothing else: the same one-use, 24-hour, five-tries code a person reads aloud
// (133.2). No query, no fragment, no second path part, no percent form, no separator between the digits: one spelling,
// so nothing rides along with the code and two programs can never read one link two ways. The scheme and the word
// "friend" are taken in any ASCII case (RFC 3986 says both are case-insensitive, and a phone's keyboard or a mail
// program may write "Deepnile://"); the link the program makes is all lower case.
#pragma once
#include <string>

namespace dnlink {

static const size_t MAX_BYTES = 64;          // an address longer than this is never read (LK-I6)
static const size_t CODE_DIGITS = 9;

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
inline void wipe(std::string& s) {           // a code is not left in freed memory
    volatile char* p = s.empty() ? nullptr : &s[0];
    for (size_t i = 0; i < s.size(); i++) p[i] = 0;
    s.clear();
}
inline bool nine_digits(const std::string& s) {
    if (s.size() != CODE_DIGITS) return false;
    for (char c : s) if (c < '0' || c > '9') return false;
    return true;
}

// Reads a friend's link. nullptr: it is one, and CODE holds its nine digits. Else why not, one fixed word (never a
// part of the address): "long" (past 64 bytes), "form" (a space, a control byte or a byte past ASCII), "scheme" (not
// deepnile:), "kind" (not deepnile://friend), "code" (a friend's link whose code is not exactly nine digits with
// nothing after them).
inline const char* friend_parse(const std::string& s, std::string& code) {
    code.clear();
    if (s.size() > MAX_BYTES) return "long";
    for (unsigned char c : s) if (c < 0x21 || c > 0x7e) return "form";
    if (!starts_nocase(s, "deepnile:")) return "scheme";
    if (!starts_nocase(s, "deepnile://friend")) return "kind";
    const size_t host_end = 17;              // strlen("deepnile://friend")
    if (s.size() > host_end && s[host_end] != '/' && s[host_end] != '?' && s[host_end] != '#') return "kind";   // deepnile://friends, deepnile://friend.x, deepnile://friend:1, deepnile://friend@x
    if (s.size() != host_end + 1 + CODE_DIGITS || s[host_end] != '/') return "code";
    std::string d = s.substr(host_end + 1);
    if (!nine_digits(d)) { wipe(d); return "code"; }
    code.swap(d);
    return nullptr;
}
// The link of a code; empty unless the code is nine digits.
inline std::string friend_make(const std::string& code) { return nine_digits(code) ? "deepnile://friend/" + code : std::string(); }

// What a frame does with an address the system handed it (137.4): FRIEND, the code goes to the page's field; FRIEND_BAD,
// a friend's link that is not whole, the page says so and nothing is kept; DROP, anything else, dropped and logged
// without its content (the pages' own deepnile://app/ among them: LK-I3).
enum Outside { FRIEND = 0, FRIEND_BAD = 1, DROP = 2 };
inline Outside outside(const std::string& address, std::string& code, const char** why = nullptr) {
    const char* w = friend_parse(address, code);
    if (why) *why = w;
    if (!w) return FRIEND;
    return w[0] == 'c' ? FRIEND_BAD : DROP;   // "code" alone
}

// The cases, for each program's own selftest: nullptr when every one holds, else the first that does not.
inline const char* selftest_fail() {
    std::string c;
    auto why = [&](const char* s) { const char* w = friend_parse(s, c); return std::string(w ? w : ""); };
    if (why("deepnile://friend/428913705") != "" || c != "428913705") return "a friend's link gives its nine digits";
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
    if (why(("deepnile://friend/428913705" + std::string(40, '0')).c_str()) != "long" || why(std::string(65, 'a').c_str()) != "long" || why(std::string(64, 'a').c_str()) != "scheme") return "an address past 64 bytes is refused before it is read";
    {
        std::string nul("deepnile://friend/428913705", 27); nul += '\0';
        if (std::string(friend_parse(nul, c) ? friend_parse(nul, c) : "") != "form") return "a NUL byte is refused";
    }
    std::string k; const char* w = nullptr;
    if (outside("deepnile://friend/428913705", k, &w) != FRIEND || k != "428913705" || w) return "from outside: a friend's link";
    if (outside("deepnile://friend/4289", k, &w) != FRIEND_BAD || !k.empty()) return "from outside: a friend's link that is not whole";
    if (outside("deepnile://app/main/index.html", k) != DROP || outside("deepnile://settings", k) != DROP || outside("file:///etc/passwd", k) != DROP || outside("--engine", k) != DROP || !k.empty()) return "from outside: everything else dropped";
    return nullptr;
}

}  // namespace dnlink
