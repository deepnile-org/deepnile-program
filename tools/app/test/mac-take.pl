#!/usr/bin/perl
# DeepNile lab (round F3-M3a, 12 Dec 2026): big files between the PC and the lab's Mac on the home network, for
# mac-prog.sh's words take and give. The control script's own file port (lab-recv.pl, TCP 50055) gives up after 120 s
# for the whole file: 20 GB of member files do not fit in it.
#   perl mac-take.pl take DIR PEER PORT SIZE SHA40 [SIZE SHA40 ...]
#     listens on PORT and takes only connections from PEER (the PC's address); each connection is one file: the PC
#     sends "NAME SIZE SHA256" and a newline; the file is taken only when its size and its SHA-256's first 40 hex are
#     one of the pairs given here (the pairs came through the control port, under its token: a stranger on the network
#     cannot place a file). The answer: "HAVE SIZE" (DIR/NAME is there already, the same SHA-256: nothing sent),
#     "REFUSED why", or "GO"; after GO the PC sends SIZE bytes, written to DIR/NAME.part and checked on the way; the
#     answer then "OK SIZE" (renamed to DIR/NAME, its SHA-256 beside it in DIR/NAME.sha256) or "BAD why" (the part
#     removed: it is the run's own). It ends when every pair is taken, after 30 min without a connection, or after
#     2 min without a byte inside a file. Exit 0: every pair taken; 3 otherwise.
#   perl mac-take.pl give FILE PEER PORT
#     serves FILE once, to PEER only: "SIZE SHA256" and a newline, then the bytes; waits up to 2 min for the
#     connection and 1 min for the PC's "OK". Exit 0 when the PC said OK.
# Never more than one connection at a time; nothing outside DIR is written.
use strict; use warnings; use IO::Socket::INET; use IO::Select; use Digest::SHA; use Time::HiRes qw(time);
$| = 1;
my $mode = shift // '';
sub say_ { my $t = sprintf '%02d:%02d:%02d', (localtime)[2, 1, 0]; print "$t take: @_\n"; }
sub readline_ {   # one line of at most 400 bytes, 60 s at most
  my ($c) = @_; my ($l, $ch) = ('', ''); my $s = IO::Select->new($c);
  while (length($l) < 400) {
    return undef unless $s->can_read(60);
    my $r = sysread($c, $ch, 1); return undef unless $r;
    return $l if $ch eq "\n"; $l .= $ch;
  }
  return undef;
}
sub listener { my ($port) = @_; IO::Socket::INET->new(LocalPort => $port, Listen => 2, ReuseAddr => 1, Proto => 'tcp') or die "listen on $port: $!\n"; }
sub free_mb { my ($d) = @_; my @l = `df -m "$d" 2>/dev/null`; return 0 unless @l >= 2; my @f = split ' ', $l[1]; return $f[3] // 0; }

if ($mode eq 'take') {
  my ($dir, $peer, $port, @pairs) = @ARGV;
  die "usage: take DIR PEER PORT SIZE SHA40 ...\n" unless defined $port && -d $dir && $peer =~ /^\d+\.\d+\.\d+\.\d+$/ && $port =~ /^\d+$/ && @pairs >= 2 && @pairs % 2 == 0;
  my %want;
  while (@pairs) { my ($sz, $h) = splice @pairs, 0, 2; die "not a size: $sz\n" unless $sz =~ /^\d{1,14}$/; die "not 40 hex: $h\n" unless $h =~ /^[0-9a-f]{40}$/; $want{"$sz:$h"} = 0; }
  my $l = listener($port); my $ls = IO::Select->new($l);
  say_(scalar(keys %want) . " file(s) asked, on TCP $port, from the PC's address only; " . free_mb($dir) . " MB free");
  my $t_last = time;
  while (grep { !$want{$_} } keys %want) {
    if (!$ls->can_read(30)) { if (time - $t_last > 1800) { say_('30 min without a connection: the end'); last } next; }
    my $c = $l->accept or next; $t_last = time;
    if (($c->peerhost // '') ne $peer) { say_('a connection from another address: closed'); close $c; next; }
    my $hd = readline_($c);
    my ($name, $size, $sha) = defined $hd ? split(' ', $hd) : ();
    if (!defined $sha || $name !~ /^[A-Za-z0-9][A-Za-z0-9._-]{0,119}$/ || $size !~ /^\d{1,14}$/ || $sha !~ /^[0-9a-f]{64}$/) { print $c "REFUSED not a header\n"; close $c; say_('a header refused'); next; }
    my $key = "$size:" . substr($sha, 0, 40);
    if (!exists $want{$key}) { print $c "REFUSED not asked\n"; close $c; say_("$name: not asked (its size and SHA-256 are not in the word): refused"); next; }
    my $f = "$dir/$name";
    if (-f $f && -s $f == $size && -f "$f.sha256") {
      open(my $hf, '<', "$f.sha256"); my $old = <$hf> // ''; close $hf; chomp $old;
      if ($old eq $sha) { print $c "HAVE $size\n"; close $c; $want{$key} = 1; say_("$name: here already ($size bytes, the same SHA-256)"); next; }
    }
    if (free_mb($dir) < $size / 1048576 + 10240) { print $c "REFUSED no room\n"; close $c; say_("$name: refused: under its size and 10 GB free"); next; }
    print $c "GO\n";
    open(my $o, '>', "$f.part") or do { say_("$name: cannot write: $!"); close $c; next; }; binmode $o;
    my ($got, $buf, $d, $cs, $t0, $tm) = (0, '', Digest::SHA->new(256), IO::Select->new($c), time, time);
    while ($got < $size) {
      last unless $cs->can_read(120);
      my $want_n = $size - $got; $want_n = 1048576 if $want_n > 1048576;
      my $r = sysread($c, $buf, $want_n); last unless $r;
      print $o $buf or last; $d->add($buf); $got += $r;
      if (time - $tm >= 60) { $tm = time; say_(sprintf('%s: %.1f of %.1f GB (%.0f MB/s)', $name, $got / 1e9, $size / 1e9, $got / 1e6 / ($tm - $t0))); }
    }
    close $o; my $h = $d->hexdigest; my $dt = time - $t0;
    if ($got == $size && $h eq $sha) {
      rename "$f.part", $f; open(my $hf, '>', "$f.sha256"); print $hf "$sha\n"; close $hf;
      print $c "OK $got\n"; $want{$key} = 1; say_(sprintf('%s: taken, %d bytes in %.0f s (%.0f MB/s), its SHA-256 the one asked', $name, $got, $dt, $got / 1e6 / ($dt || 1)));
    } else {
      unlink "$f.part"; print $c "BAD got $got of $size\n"; say_("$name: BAD: $got of $size bytes" . ($got == $size ? ', another SHA-256' : '') . ': removed');
    }
    close $c;
  }
  my $n = grep { $want{$_} } keys %want; my $all = scalar keys %want;
  say_("$n of $all taken; " . free_mb($dir) . " MB free");
  exit($n == $all ? 0 : 3);
} elsif ($mode eq 'give') {
  my ($file, $peer, $port) = @ARGV;
  die "usage: give FILE PEER PORT\n" unless defined $port && -f $file && $peer =~ /^\d+\.\d+\.\d+\.\d+$/ && $port =~ /^\d+$/;
  my $size = -s $file; my $sha = Digest::SHA->new(256)->addfile($file)->hexdigest;
  my $l = listener($port); my $ls = IO::Select->new($l); my $t0 = time;
  say_("giving one file of $size bytes on TCP $port, to the PC's address only (2 min)");
  while (time - $t0 < 120) {
    next unless $ls->can_read(5);
    my $c = $l->accept or next;
    if (($c->peerhost // '') ne $peer) { say_('a connection from another address: closed'); close $c; next; }
    print $c "$size $sha\n";
    open(my $i, '<', $file) or die "open: $!\n"; binmode $i; my $buf;
    while (my $r = read($i, $buf, 1048576)) { print $c $buf or last; }
    close $i;
    my $a = readline_($c) // ''; close $c;
    if ($a =~ /^OK/) { say_("given: $size bytes, the PC said OK"); exit 0; }
    say_("the PC said: " . ($a eq '' ? 'nothing' : $a)); exit 3;
  }
  say_('no connection from the PC in 2 min'); exit 3;
} else {
  die "usage: mac-take.pl take DIR PEER PORT SIZE SHA40 ... | give FILE PEER PORT\n";
}
