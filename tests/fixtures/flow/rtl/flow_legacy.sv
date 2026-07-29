// Chisel/firtool emits plain `always @(posedge ...)` rather than always_ff,
// and `always @(*)` rather than always_comb. Both must be classified by their
// timing control, not by the keyword.
module flow_legacy (
    input  logic       clk,
    input  logic [7:0] din,
    output logic [7:0] q,
    output logic [7:0] c
);
    always @(posedge clk) begin
        q <= din;
    end

    always @(*) begin
        c = din;
    end
endmodule
