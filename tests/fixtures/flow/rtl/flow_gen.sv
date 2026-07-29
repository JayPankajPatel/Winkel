// Logic inside a generate block. These members are not direct members of the
// instance body, so a body-only walk misses them entirely.
module flow_gen #(parameter int ENABLE = 1) (
    input  logic       clk,
    input  logic [7:0] din,
    output logic [7:0] dout
);
    generate
        if (ENABLE) begin : g_blk
            logic [7:0] inner;
            always_ff @(posedge clk) begin
                inner <= din;
            end
            assign dout = inner;
        end
    endgenerate
endmodule
