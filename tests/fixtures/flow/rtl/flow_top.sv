module flow_top (
    input  logic       clk,
    input  logic       sel,
    input  logic [7:0] src,
    input  logic [2:0] addr,
    output logic [7:0] snk,
    output logic [7:0] snk2
);
    logic [7:0] mid_a, mid_b;
    logic [7:0] p, q, r, s;
    logic [7:0] mem [8];

    flow_leaf u_a (.clk(clk), .din(src),   .sel(sel), .dout(mid_a), .alt(mid_b));
    flow_leaf u_b (.clk(clk), .din(mid_a), .sel(sel), .dout(snk),   .alt());

    // Two independent assignments in one block: r must reach p and s must
    // reach q, with no crossing between them.
    always_ff @(posedge clk) begin
        p <= r;
        q <= s;
    end

    // Feedback loop: `count` is its own driver, so its cone is cyclic and it
    // has no root driver at all.
    logic [7:0] count;
    always_ff @(posedge clk) begin
        count <= count + 1'b1;
    end

    // `addr` is read to pick the element; it is not a sink.
    always_ff @(posedge clk) begin
        mem[addr] <= src;
    end

    logic [7:0] gen_out;
    flow_gen u_gen (.clk(clk), .din(src), .dout(gen_out));

    logic [7:0] legacy_q, legacy_c;
    flow_legacy u_legacy (.clk(clk), .din(src), .q(legacy_q), .c(legacy_c));

    assign snk2 = mem[0] + p + q + mid_b + legacy_q + legacy_c + count + gen_out;
endmodule
