package AWHHeartbeat;
use strict;
use warnings;
use HTTP::Tiny;
use JSON::PP qw(encode_json);

sub send_heartbeat {
    my (%args) = @_;
    my $base_url   = $args{base_url}   || $ENV{AWH_BASE_URL} || 'http://127.0.0.1:8000';
    my $scraper_id = $args{scraper_id} or die "scraper_id is required";

    my $payload = {
        execution_id           => $args{execution_id},
        process_status         => $args{status}    || 'Running',
        processed_record_count => int($args{processed} || 0),
        success_count          => int($args{success}   || 0),
        failure_count          => int($args{failures}  || 0),
        current_stage          => $args{stage}     || 'extracting',
        error_summary          => $args{error_summary},
    };

    my $http = HTTP::Tiny->new(timeout => 5);
    my $res = $http->post(
        "$base_url/api/v1/scrapers/$scraper_id/heartbeat",
        {
            headers => { 'Content-Type' => 'application/json' },
            content => encode_json($payload),
        }
    );
    return $res->{success} ? 1 : 0;
}

1;
