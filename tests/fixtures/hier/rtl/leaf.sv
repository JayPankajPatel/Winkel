module leaf #(parameter int ID = 0) (
    input  logic clk,
    input  logic [7:0] din,
    output logic [7:0] dout,
    output logic       spare   // deliberately left unconnected by some parents
);
    always_ff @(posedge clk) dout <= din + ID[7:0];
    assign spare = 1'b0;
endmodule
