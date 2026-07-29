module warn_top (
    input  logic [7:0] wide,
    output logic [3:0] narrow
);
    // Width truncation: elaborates fine, but slang warns [-Wwidth-trunc].
    assign narrow = wide;
endmodule
