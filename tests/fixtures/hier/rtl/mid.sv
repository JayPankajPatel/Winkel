module mid (
    input  logic       clk,
    input  logic [7:0] din,
    output logic [7:0] dout
);
    // `bus` is also the name of a net in hier_top: same name, different scope,
    // so the graph must not merge them.
    logic [7:0] bus;

    leaf #(.ID(1)) u_leaf_a (
        .clk  (clk),
        .din  (din),
        .dout (bus),
        .spare()          // unconnected port: pc.expression is None
    );

    leaf #(.ID(2)) u_leaf_b (
        .clk  (clk),
        .din  (bus),
        .dout (dout),
        .spare()
    );
endmodule
