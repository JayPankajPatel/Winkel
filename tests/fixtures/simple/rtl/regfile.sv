`include "defs.svh"

// Sequential block: exercises the `always_ff` driver kind, which Stage 2 tags
// so combinational-only filtering can drop these edges later.
module regfile (
    input  logic               clk,
    input  logic               rst_n,
    input  logic [`DATA_W-1:0] din,
    output logic [`DATA_W-1:0] dout
);

    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n)
            dout <= '0;
        else
            dout <= din;
    end

endmodule
