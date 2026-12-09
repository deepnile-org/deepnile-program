// The cases of tools/installer/linux/mimeapps.h (docs/program-spec.md 137.4 on Linux; round P145): the one line a
// per-user install keeps in the user's mimeapps.list, text in and text out. Standard C++ alone, so any compiler builds
// it:   g++ -std=c++17 -Wall -Wextra tools/installer/test/mimeapps_check.cpp -o mimeapps_check   (or cl /std:c++17 /EHsc)
// Prints one line a case and "mimeapps holds: N WRONG"; exits 0 only when N is 0.
#include "../linux/mimeapps.h"
#include <cstdio>

using dnmime::Add;
using dnmime::Drop;
using std::string;

static int g_wrong = 0;
static void say(const char* id, bool ok, const char* what) {
    printf("%s %s: %s\n", id, ok ? "ok" : "WRONG", what);
    if (!ok) g_wrong++;
}
static const string K = "x-scheme-handler/deepnile";
static const string I = "org.deepnile.DeepNile.link.desktop";
static const string OURS = K + "=" + I + ";";

int main() {
    string out; int bad = -1;

    // MA1: no file, or an empty one: the fresh file
    say("MA1", dnmime::add("", out, bad) == Add::CHANGED && out == "[Default Applications]\n" + OURS + "\n" && out == dnmime::fresh_text(),
        "an empty text gives the fresh file: the one group and our one key");

    // MA2: no such group: added at the end; every byte before it kept; a last line with no ending gets one
    {
        string a = "# mine\n[Added Associations]\ntext/html=firefox.desktop;\n\n[Removed Associations]\nimage/png=gimp.desktop;\n";
        bool ok = dnmime::add(a, out, bad) == Add::CHANGED && out == a + "[Default Applications]\n" + OURS + "\n";
        string b = "[Added Associations]\ntext/html=firefox.desktop;";
        ok = ok && dnmime::add(b, out, bad) == Add::CHANGED && out == b + "\n[Default Applications]\n" + OURS + "\n";
        say("MA2", ok, "no [Default Applications]: the group and the key added at the end, the rest byte for byte");
    }

    // MA3: the group is there: our key after its last key; the blank line, the comment and the next group untouched
    const string three = "[Default Applications]\ntext/html=firefox.desktop\n  # a note\nx-scheme-handler/mailto = thunderbird.desktop;\n\n"
                         "[Added Associations]\n\xD8\xB9=\xD8\xA8.desktop;\n";
    {
        string want = "[Default Applications]\ntext/html=firefox.desktop\n  # a note\nx-scheme-handler/mailto = thunderbird.desktop;\n" + OURS + "\n\n"
                      "[Added Associations]\n\xD8\xB9=\xD8\xA8.desktop;\n";
        say("MA3", dnmime::add(three, out, bad) == Add::CHANGED && out == want, "the group there: our key after its last key, every other byte kept");
    }

    // MA4: the group with no key, as the file's last line with no ending; and with only a comment under it
    {
        bool ok = dnmime::add("[Default Applications]", out, bad) == Add::CHANGED && out == "[Default Applications]\n" + OURS + "\n";
        ok = ok && dnmime::add("[Default Applications]\n# none yet\n", out, bad) == Add::CHANGED && out == "[Default Applications]\n" + OURS + "\n# none yet\n";
        say("MA4", ok, "a group with no key: ours right under its header");
    }

    // MA5: ours already: nothing to write, whatever the line's own spelling
    {
        bool ok = true;
        for (const string& v : {K + "=" + I + ";", K + "=" + I, K + " = " + I + " ;", "  " + K + "=other.desktop;" + I + ";", K + "=" + I + ";other.desktop;"}) {
            string a = "[Default Applications]\n" + v + "\n";
            ok = ok && dnmime::add(a, out, bad) == Add::ALREADY && out == a;
        }
        say("MA5", ok, "the key names DeepNile already (five spellings): ALREADY, the text unchanged");
    }

    // MA6: another program set for the scheme: the user's choice, kept
    {
        string a = "[Default Applications]\n" + K + "=other.desktop;\n";
        say("MA6", dnmime::add(a, out, bad) == Add::OTHER && out == a, "another handler is kept: OTHER, the text unchanged");
    }

    // MA7: the key with no program at all: ours written in its line
    {
        string a = "[Default Applications]\n" + K + "=\ntext/html=firefox.desktop;\n";
        say("MA7", dnmime::add(a, out, bad) == Add::CHANGED && out == "[Default Applications]\n" + OURS + "\ntext/html=firefox.desktop;\n",
            "the key with an empty value: our line in its place");
    }

    // MA8: the user took DeepNile off the scheme: kept
    {
        string a = "[Removed Associations]\n" + K + "=" + I + ";\n";
        say("MA8", dnmime::add(a, out, bad) == Add::REMOVED && out == a, "[Removed Associations] names DeepNile for the scheme: REMOVED, the text unchanged");
    }

    // MA9: a file of CRLF lines: ours end the same way
    {
        string a = "[Added Associations]\r\ntext/html=firefox.desktop;\r\n";
        say("MA9", dnmime::add(a, out, bad) == Add::CHANGED && out == a + "[Default Applications]\r\n" + OURS + "\r\n", "CRLF lines: the added lines end with CRLF too");
    }

    // MA10: not of the form: BAD, the text unchanged, the line named
    {
        struct { string text; int line; } bads[] = {
            {K + "=" + I + ";\n", 1},                                          // a key before any group
            {"[Default Applications]\ntext/html=a.desktop\nnot a key line\n", 3}, // no '='
            {"[Default Applications\ntext/html=a.desktop\n", 1},                // a group not closed
            {"[]\n", 1},                                                        // a group with no name
            {"\xEF\xBB\xBF[Default Applications]\n", 1},                        // a byte order mark: GLib refuses the file too
            {"[Default Applications]\n=a.desktop\n", 2},                        // no key
            {string("[Default Applications]\ntext/html=\xFF.desktop\n"), 0},    // not UTF-8
            {string("[Default Applications]\n\xC0\xAF=a\n"), 0},                // an overlong form
            {string("[Default Applications]\n\xED\xA0\x80=a\n"), 0},            // a surrogate
            {string("[Default Applications]\na=b\0c\n", 29), 0},                // a NUL
            {"[Default Applications]\n# " + string(dnmime::MAX_BYTES, 'x') + "\n", 0},   // past 1 MiB
        };
        bool ok = true;
        for (auto& b : bads) {
            bad = -1;
            ok = ok && dnmime::add(b.text, out, bad) == Add::BAD && out == b.text && bad == b.line;
            bad = -1;
            ok = ok && dnmime::drop(b.text, out, bad) == Drop::BAD && out == b.text && bad == b.line;
        }
        say("MA10", ok, "eleven texts not of the form: BAD for the install and the removal, each unchanged, its line named");
    }

    // MA11: a second install changes nothing
    {
        string once, twice;
        bool ok = dnmime::add(three, once, bad) == Add::CHANGED && dnmime::add(once, twice, bad) == Add::ALREADY && twice == once;
        say("MA11", ok, "the install's change made twice is made once");
    }

    // MA12: the removal's first end: a file that was the install's own
    {
        say("MA12", dnmime::drop(dnmime::fresh_text(), out, bad) == Drop::OURS_ALONE, "the fresh file less our key is the install's own: OURS_ALONE");
    }

    // MA13: the removal's second end: a file with other lines is as it was before the install, byte for byte
    {
        string with, back;
        bool ok = dnmime::add(three, with, bad) == Add::CHANGED && dnmime::drop(with, back, bad) == Drop::CHANGED && back == three;
        say("MA13", ok, "installed then removed over a file with the group: the first text byte for byte");
    }

    // MA14: where the install added the group, its header stays (it may be the user's by now); nothing else differs
    {
        string a = "[Added Associations]\ntext/html=firefox.desktop;\n", with, back;
        bool ok = dnmime::add(a, with, bad) == Add::CHANGED && dnmime::drop(with, back, bad) == Drop::CHANGED && back == a + "[Default Applications]\n";
        say("MA14", ok, "installed then removed over a file without the group: the first text and the group's header");
    }

    // MA15: the removal's third end: other programs in the key stay, in their order, the line's own ending of its list kept
    {
        string a = "[Default Applications]\n" + K + "=first.desktop;" + I + ";second.desktop;\n";
        bool ok = dnmime::drop(a, out, bad) == Drop::CHANGED && out == "[Default Applications]\n" + K + "=first.desktop;second.desktop;\n";
        string b = "[Default Applications]\n" + K + " = " + I + ";second.desktop\n";
        ok = ok && dnmime::drop(b, out, bad) == Drop::CHANGED && out == "[Default Applications]\n" + K + " = second.desktop\n";
        say("MA15", ok, "DeepNile taken out of a key that names others too: they stay");
    }

    // MA16: nothing of ours: nothing to write; the key in another group is not ours to take
    {
        string a = "[Default Applications]\n" + K + "=other.desktop;\n[Added Associations]\n" + K + "=" + I + ";\n";
        bool ok = dnmime::drop(a, out, bad) == Drop::NOT_THERE && out == a;
        ok = ok && dnmime::drop("", out, bad) == Drop::NOT_THERE && out.empty();
        say("MA16", ok, "the key does not name DeepNile in [Default Applications]: NOT_THERE, the text unchanged");
    }

    // MA17: the group written twice: the removal takes ours from both
    {
        string a = "[Default Applications]\n" + OURS + "\n[Added Associations]\na/b=c.desktop;\n[Default Applications]\n" + OURS + "\n";
        say("MA17", dnmime::drop(a, out, bad) == Drop::CHANGED && out == "[Default Applications]\n[Added Associations]\na/b=c.desktop;\n[Default Applications]\n",
            "the group twice: our key taken out of both");
    }

    // MA18: the key in [Added Associations] does not make DeepNile the default: the install still writes its own
    {
        string a = "[Added Associations]\n" + K + "=" + I + ";\n";
        say("MA18", dnmime::add(a, out, bad) == Add::CHANGED && out == a + "[Default Applications]\n" + OURS + "\n", "the key in another group does not count");
    }

    // MA19: the key twice: a reader keeps the last, so the last decides
    {
        string a = "[Default Applications]\n" + OURS + "\n" + K + "=other.desktop;\n";
        string b = "[Default Applications]\n" + K + "=other.desktop;\n" + OURS + "\n";
        bool ok = dnmime::add(a, out, bad) == Add::OTHER && out == a && dnmime::add(b, out, bad) == Add::ALREADY && out == b;
        say("MA19", ok, "the key twice: its last line decides");
    }

    // MA20: the UTF-8 reader's own edges
    {
        bool ok = dnmime::utf8_ok("") && dnmime::utf8_ok("abc") && dnmime::utf8_ok("\xD8\xB9\xD8\xB1\xD8\xA8\xD9\x8A") && dnmime::utf8_ok("\xF0\x9F\x8C\x8A") &&
                  dnmime::utf8_ok("\xF4\x8F\xBF\xBF") && !dnmime::utf8_ok("\xF4\x90\x80\x80") && !dnmime::utf8_ok("\xE0\x80\x80") && !dnmime::utf8_ok("\xD8") &&
                  !dnmime::utf8_ok("\x80") && !dnmime::utf8_ok("\xF8\x88\x80\x80\x80") && !dnmime::utf8_ok(string("a\0b", 3));
        say("MA20", ok, "UTF-8: Arabic and four-byte forms taken; overlong, cut short, past U+10FFFF and NUL refused");
    }

    printf("mimeapps holds: %d WRONG\n", g_wrong);
    return g_wrong ? 1 : 0;
}
