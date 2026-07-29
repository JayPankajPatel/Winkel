`include "defs.svh"

// Top level: two sibling instances sharing nets, so Stage 1 has a real
// module-level edge to find and Stage 3 has a source->sink path to trace
// (opnd_a -> u_alu.y -> alu_result -> u_regfile.dout -> result).
module chip_top (
    input  logic               clk,
    input  logic               rst_n,
    input  logic [`DATA_W-1:0] opnd_a,
    input  logic [`DATA_W-1:0] opnd_b,
    input  logic               sub,
    output logic [`DATA_W-1:0] result
);

    logic [`DATA_W-1:0] alu_result;

    alu u_alu (
        .a  (opnd_a),
        .b  (opnd_b),
        .sub(sub),
        .y  (alu_result)
    );

    regfile u_regfile (
        .clk  (clk),
        .rst_n(rst_n),
        .din  (alu_result),
        .dout (result)
    );

`ifdef ENABLE_MONITOR
    // Only elaborated when the filelist supplies +define+ENABLE_MONITOR, so
    // tests can prove filelist defines actually reach the preprocessor.
    monitor u_monitor (
        .clk (clk),
        .data(result)
    );
`endif

endmodule
