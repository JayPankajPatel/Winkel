module bad_top (
    output logic [7:0] o
);
    // `undeclared_sig` is never declared: an elaboration-time error that
    // parses cleanly, so only semantic diagnostics catch it.
    assign o = undeclared_sig;
endmodule
