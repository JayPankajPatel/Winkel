`include "defs.svh"

module monitor (
    input logic               clk,
    input logic [`DATA_W-1:0] data
);

    logic [`DATA_W-1:0] last;

    always_ff @(posedge clk) begin
        last <= data;
    end

endmodule
