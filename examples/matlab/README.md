# MATLAB example: smoothing and sharpening filters

`image_filters.m` is an Image Processing practical: it applies a 3×3 averaging
filter and a 3×3 sharpening filter to `cameraman.tif` and shows the three images
side by side.

LabForge runs MATLAB sheets in GNU Octave (build the image with
`--build-arg WITH_OCTAVE=1`). The harness `core/execution/harness/lf_octave.m`
loads the image package, keeps figures off-screen and saves each one as
`figure_NN.png`, which goes into the report as the program's real output.
Standard sample images such as `cameraman.tif` are provided from
`.runtime/matlab/images`.

`tests/unit/test_execution.py::test_matlab_filters_example_produces_its_figure`
runs this file when Octave is installed and is skipped otherwise.
