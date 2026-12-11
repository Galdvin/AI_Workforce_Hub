#!/usr/bin/perl
use strict;
use warnings;
use FindBin qw($Bin);
use lib "$Bin/../../integrations/perl";
use AWHHeartbeat;

my $scraper_id = $ARGV[0] || 'sample-perl-hotel';
AWHHeartbeat::send_heartbeat(
    scraper_id => $scraper_id,
    status     => 'Running',
    processed  => 50,
    success    => 49,
    failures   => 1,
    stage      => 'parsing_hotel_rates',
);

print "Perl sample scraper heartbeat sent for $scraper_id\n";
AWHHeartbeat::send_heartbeat(
    scraper_id => $scraper_id,
    status     => 'Completed',
    processed  => 100,
    success    => 99,
    failures   => 1,
    stage      => 'completed',
);
