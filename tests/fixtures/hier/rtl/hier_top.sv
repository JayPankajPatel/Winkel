module hier_top #(parameter int LANES = 2) (
    input  logic       clk,
    input  logic [7:0] din,
    output logic [7:0] dout
);
    logic [7:0] bus;

    // Referenced from two different instances' port connections below. It is a
    // parameter, not a net, so it must not show up as a shared signal.
    localparam int SEL = 1;

    mid u_mid (
        .clk (clk),
        .din (din),
        .dout(bus)
    );

    // A second instance of the same module. Its internal `bus` is a different
    // net from u_mid's, so the two instances' children must stay unlinked.
    mid u_mid_b (
        .clk (clk),
        .din (din),
        .dout()
    );

    // Generate block: the instance inside is not a direct member of the top
    // body, but it shares `bus` with u_mid and must still appear.
    generate
        if (LANES > 1) begin : g_lane
            leaf #(.ID(3)) u_gen_leaf (
                .clk  (clk),
                .din  (bus + SEL),
                .dout (dout),
                .spare()
            );
        end
    endgenerate

    // Instance array sharing `clk` with everything above.
    logic [7:0] arr_out [2];
    for (genvar i = 0; i < 2; i++) begin : g_arr
        leaf #(.ID(i)) u_arr (
            .clk  (clk),
            .din  (bus + SEL),
            .dout (arr_out[i]),
            .spare()
        );
    end
endmodule
