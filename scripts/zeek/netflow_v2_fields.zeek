##! Export packet-level NetFlow V2 parity fields into Zeek conn.log.
##!
##! Tested on Zeek 9.0.2 (/opt/zeek/bin/zeek).
##! Populates 20 `nf_*` fields on Conn::Info from per-packet headers
##! (`new_packet`), including direct RFC-1982 TCP sequence tracking for
##! retransmission counts/bytes (works across all TCP flows even when no L7
##! stream reassembler is attached), then copies them into `c$conn` inside
##! `connection_state_remove` (&priority=3, after Conn::set_conn at +5 and
##! before Log::write at -5).

@load base/protocols/conn

module NFv2;

const SEQ_MOD: count = 4294967296;  # 2^32
const SEQ_HALF: count = 2147483648; # 2^31

export {
	type State: record {
		min_ttl:          count &optional;
		max_ttl:          count &optional;
		win_max_in:       count &optional;
		win_max_out:      count &optional;
		min_pkt_len:      count &optional;
		max_pkt_len:      count &optional;
		hist_0_128:       count &default=0;
		hist_128_256:     count &default=0;
		hist_256_512:     count &default=0;
		hist_512_1024:    count &default=0;
		hist_1024_1514:   count &default=0;
		tcp_flags:        count &default=0;
		client_tcp_flags: count &default=0;
		server_tcp_flags: count &default=0;
		rexmit_in_pkts:   count &default=0;
		rexmit_in_bytes:  count &default=0;
		rexmit_out_pkts:  count &default=0;
		rexmit_out_bytes: count &default=0;
		orig_max_seq_end: count &optional;
		resp_max_seq_end: count &optional;
		orig_first_ts:    time  &optional;
		orig_last_ts:     time  &optional;
		resp_first_ts:    time  &optional;
		resp_last_ts:     time  &optional;
	};
}

redef record Conn::Info += {
	nf_min_ttl:          count  &optional &log;
	nf_max_ttl:          count  &optional &log;
	nf_win_max_in:       count  &optional &log;
	nf_win_max_out:      count  &optional &log;
	nf_min_pkt_len:      count  &optional &log;
	nf_max_pkt_len:      count  &optional &log;
	nf_hist_0_128:       count  &default=0 &log;
	nf_hist_128_256:     count  &default=0 &log;
	nf_hist_256_512:     count  &default=0 &log;
	nf_hist_512_1024:    count  &default=0 &log;
	nf_hist_1024_1514:   count  &default=0 &log;
	nf_tcp_flags:        count  &default=0 &log;
	nf_client_tcp_flags: count  &default=0 &log;
	nf_server_tcp_flags: count  &default=0 &log;
	nf_rexmit_in_pkts:   count  &default=0 &log;
	nf_rexmit_in_bytes:  count  &default=0 &log;
	nf_rexmit_out_pkts:  count  &default=0 &log;
	nf_rexmit_out_bytes: count  &default=0 &log;
	nf_dur_in_ms:        double &optional &log;
	nf_dur_out_ms:       double &optional &log;
};

redef record connection += {
	nf_state: NFv2::State &optional;
};

function get_state(c: connection): State
	{
	if ( ! c?$nf_state )
		c$nf_state = State();
	return c$nf_state;
	}

event new_packet(c: connection, p: pkt_hdr)
	{
	local pkt_len: count;
	local ttl: count;
	local src_ip: addr;

	if ( p?$ip )
		{
		pkt_len = p$ip$len;
		ttl = p$ip$ttl;
		src_ip = p$ip$src;
		}
	else if ( p?$ip6 )
		{
		# IPv6 header length is fixed at 40 bytes; ip6$len is payload length.
		pkt_len = p$ip6$len + 40;
		ttl = p$ip6$hlim;
		src_ip = p$ip6$src;
		}
	else
		return;

	local st = get_state(c);

	local is_orig: bool;
	if ( c$id$orig_h != c$id$resp_h )
		is_orig = ( src_ip == c$id$orig_h );
	else if ( p?$tcp )
		is_orig = ( p$tcp$sport == c$id$orig_p );
	else if ( p?$udp )
		is_orig = ( p$udp$sport == c$id$orig_p );
	else
		is_orig = T;

	if ( ! st?$min_ttl || ttl < st$min_ttl )
		st$min_ttl = ttl;
	if ( ! st?$max_ttl || ttl > st$max_ttl )
		st$max_ttl = ttl;

	if ( ! st?$min_pkt_len || pkt_len < st$min_pkt_len )
		st$min_pkt_len = pkt_len;
	if ( ! st?$max_pkt_len || pkt_len > st$max_pkt_len )
		st$max_pkt_len = pkt_len;

	if ( pkt_len <= 128 )
		++st$hist_0_128;
	else if ( pkt_len <= 256 )
		++st$hist_128_256;
	else if ( pkt_len <= 512 )
		++st$hist_256_512;
	else if ( pkt_len <= 1024 )
		++st$hist_512_1024;
	else
		++st$hist_1024_1514;

	local now = network_time();
	if ( is_orig )
		{
		if ( ! st?$orig_first_ts || now < st$orig_first_ts )
			st$orig_first_ts = now;
		if ( ! st?$orig_last_ts || now > st$orig_last_ts )
			st$orig_last_ts = now;
		}
	else
		{
		if ( ! st?$resp_first_ts || now < st$resp_first_ts )
			st$resp_first_ts = now;
		if ( ! st?$resp_last_ts || now > st$resp_last_ts )
			st$resp_last_ts = now;
		}

	if ( p?$tcp )
		{
		local win = p$tcp$win;
		local flags = p$tcp$flags;
		st$tcp_flags = st$tcp_flags | flags;
		if ( is_orig )
			{
			st$client_tcp_flags = st$client_tcp_flags | flags;
			if ( ! st?$win_max_in || win > st$win_max_in )
				st$win_max_in = win;
			}
		else
			{
			st$server_tcp_flags = st$server_tcp_flags | flags;
			if ( ! st?$win_max_out || win > st$win_max_out )
				st$win_max_out = win;
			}

		# Track TCP retransmissions via 32-bit sequence progression (nProbe-style).
		local is_rst = ( flags & TH_RST ) != 0;
		local is_syn = ( flags & TH_SYN ) != 0;
		local is_fin = ( flags & TH_FIN ) != 0;
		local dl = p$tcp$dl;
		if ( ! is_rst && ( dl > 0 || is_syn || is_fin ) )
			{
			local seq = p$tcp$seq;
			local seg_len = dl + ( is_syn ? 1 : 0 ) + ( is_fin ? 1 : 0 );
			local seq_end = ( seq + seg_len ) % SEQ_MOD;

			if ( is_orig )
				{
				if ( st?$orig_max_seq_end )
					{
					local diff_in = ( st$orig_max_seq_end + SEQ_MOD - seq ) % SEQ_MOD;
					if ( diff_in > 0 && diff_in < SEQ_HALF )
						{
						# Ignore 1-byte TCP keepalive probes (seq == max_seq_end - 1).
						if ( ! ( dl == 1 && diff_in == 1 && ! is_syn && ! is_fin ) )
							{
							++st$rexmit_in_pkts;
							st$rexmit_in_bytes += pkt_len;
							}
						}
					local adv_in = ( seq_end + SEQ_MOD - st$orig_max_seq_end ) % SEQ_MOD;
					if ( adv_in > 0 && adv_in < SEQ_HALF )
						st$orig_max_seq_end = seq_end;
					}
				else
					st$orig_max_seq_end = seq_end;
				}
			else
				{
				if ( st?$resp_max_seq_end )
					{
					local diff_out = ( st$resp_max_seq_end + SEQ_MOD - seq ) % SEQ_MOD;
					if ( diff_out > 0 && diff_out < SEQ_HALF )
						{
						if ( ! ( dl == 1 && diff_out == 1 && ! is_syn && ! is_fin ) )
							{
							++st$rexmit_out_pkts;
							st$rexmit_out_bytes += pkt_len;
							}
						}
					local adv_out = ( seq_end + SEQ_MOD - st$resp_max_seq_end ) % SEQ_MOD;
					if ( adv_out > 0 && adv_out < SEQ_HALF )
						st$resp_max_seq_end = seq_end;
					}
				else
					st$resp_max_seq_end = seq_end;
				}
			}
		}
	}

event connection_flipped(c: connection)
	{
	if ( ! c?$nf_state )
		return;
	local st = c$nf_state;

	local has_win_in = st?$win_max_in;
	local tmp_win_in = has_win_in ? st$win_max_in : 0;
	local has_win_out = st?$win_max_out;
	local tmp_win_out = has_win_out ? st$win_max_out : 0;
	if ( has_win_out )
		st$win_max_in = tmp_win_out;
	else
		delete st$win_max_in;
	if ( has_win_in )
		st$win_max_out = tmp_win_in;
	else
		delete st$win_max_out;

	local tmp_flags = st$client_tcp_flags;
	st$client_tcp_flags = st$server_tcp_flags;
	st$server_tcp_flags = tmp_flags;

	local tmp_rp = st$rexmit_in_pkts;
	st$rexmit_in_pkts = st$rexmit_out_pkts;
	st$rexmit_out_pkts = tmp_rp;

	local tmp_rb = st$rexmit_in_bytes;
	st$rexmit_in_bytes = st$rexmit_out_bytes;
	st$rexmit_out_bytes = tmp_rb;

	local has_os = st?$orig_max_seq_end;
	local tmp_os = has_os ? st$orig_max_seq_end : 0;
	local has_rs = st?$resp_max_seq_end;
	local tmp_rs = has_rs ? st$resp_max_seq_end : 0;
	if ( has_rs )
		st$orig_max_seq_end = tmp_rs;
	else
		delete st$orig_max_seq_end;
	if ( has_os )
		st$resp_max_seq_end = tmp_os;
	else
		delete st$resp_max_seq_end;

	local has_of = st?$orig_first_ts;
	local tmp_of = has_of ? st$orig_first_ts : double_to_time(0.0);
	local has_rf = st?$resp_first_ts;
	local tmp_rf = has_rf ? st$resp_first_ts : double_to_time(0.0);
	if ( has_rf )
		st$orig_first_ts = tmp_rf;
	else
		delete st$orig_first_ts;
	if ( has_of )
		st$resp_first_ts = tmp_of;
	else
		delete st$resp_first_ts;

	local has_ol = st?$orig_last_ts;
	local tmp_ol = has_ol ? st$orig_last_ts : double_to_time(0.0);
	local has_rl = st?$resp_last_ts;
	local tmp_rl = has_rl ? st$resp_last_ts : double_to_time(0.0);
	if ( has_rl )
		st$orig_last_ts = tmp_rl;
	else
		delete st$orig_last_ts;
	if ( has_ol )
		st$resp_last_ts = tmp_ol;
	else
		delete st$resp_last_ts;
	}

event connection_state_remove(c: connection) &priority=3
	{
	if ( ! c?$conn || ! c?$nf_state )
		return;

	local st = c$nf_state;
	local info = c$conn;

	if ( st?$min_ttl )
		info$nf_min_ttl = st$min_ttl;
	if ( st?$max_ttl )
		info$nf_max_ttl = st$max_ttl;

	info$nf_win_max_in = st?$win_max_in ? st$win_max_in : 0;
	info$nf_win_max_out = st?$win_max_out ? st$win_max_out : 0;

	if ( st?$min_pkt_len )
		info$nf_min_pkt_len = st$min_pkt_len;
	if ( st?$max_pkt_len )
		info$nf_max_pkt_len = st$max_pkt_len;

	info$nf_hist_0_128 = st$hist_0_128;
	info$nf_hist_128_256 = st$hist_128_256;
	info$nf_hist_256_512 = st$hist_256_512;
	info$nf_hist_512_1024 = st$hist_512_1024;
	info$nf_hist_1024_1514 = st$hist_1024_1514;

	info$nf_tcp_flags = st$tcp_flags;
	info$nf_client_tcp_flags = st$client_tcp_flags;
	info$nf_server_tcp_flags = st$server_tcp_flags;

	info$nf_rexmit_in_pkts = st$rexmit_in_pkts;
	info$nf_rexmit_in_bytes = st$rexmit_in_bytes;
	info$nf_rexmit_out_pkts = st$rexmit_out_pkts;
	info$nf_rexmit_out_bytes = st$rexmit_out_bytes;

	if ( st?$orig_first_ts && st?$orig_last_ts && st$orig_last_ts > st$orig_first_ts )
		info$nf_dur_in_ms = interval_to_double(st$orig_last_ts - st$orig_first_ts) * 1000.0;
	else
		info$nf_dur_in_ms = 0.0;

	if ( st?$resp_first_ts && st?$resp_last_ts && st$resp_last_ts > st$resp_first_ts )
		info$nf_dur_out_ms = interval_to_double(st$resp_last_ts - st$resp_first_ts) * 1000.0;
	else
		info$nf_dur_out_ms = 0.0;
	}
