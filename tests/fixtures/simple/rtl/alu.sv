`include "defs.svh"

// Purely combinational datapath block: exercises `assign` and `always_comb`
// driver kinds for the Stage 2 driver graph.
module alu (
    input  logic [`DATA_W-1:0] a,
    input  logic [`DATA_W-1:0] b,
    input  logic               sub,
    output logic [`DATA_W-1:0] y
);

    logic [`DATA_W-1:0] b_eff;

    assign b_eff = sub ? (~b + 1'b1) : b;

    always_comb begin
        y = a + b_eff;
    end

endmodule
