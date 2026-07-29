// Exercises all three intra-module driver kinds. Instantiated twice by
// flow_top, so it also covers duplicated-module analysis.
module flow_leaf (
    input  logic       clk,
    input  logic [7:0] din,
    input  logic       sel,
    output logic [7:0] dout,
    output logic [7:0] alt
);
    logic [7:0] scaled;

    // comb_assign
    assign scaled = din + 8'd1;

    // comb_always, with `sel` reaching `alt` only through the branch condition.
    always_comb begin
        if (sel)
            alt = scaled;
        else
            alt = din;
    end

    // seq_always
    always_ff @(posedge clk) begin
        dout <= scaled;
    end
endmodule
