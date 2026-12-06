% Read a standard MATLAB built-in image
I = imread('cameraman.tif');

% Ensure the image is grayscale and convert to double for precision
if size(I, 3) == 3
    I = rgb2gray(I);
end
I = im2double(I);

% ==========================================
% 1. 3x3 Smoothing (Averaging) Filter
% ==========================================
smooth_filter = (1/9) * ones(3, 3);

% Apply 2D convolution for smoothing
% 'same' keeps the output image the same size as the input
I_smooth = conv2(I, smooth_filter, 'same');

% ==========================================
% 2. 3x3 Sharpening Filter
% ==========================================
% This filter enhances the center pixel relative to its neighbors
sharp_filter = [ 0 -1  0;
                -1  5 -1;
                 0 -1  0 ];

% Apply 2D convolution for sharpening
I_sharp = conv2(I, sharp_filter, 'same');

% ==========================================
% Display the images side-by-side
% ==========================================
figure('Name', 'Filter Comparison', 'NumberTitle', 'off');

subplot(1,3,1);
imshow(I);
title('Original Image');

subplot(1,3,2);
imshow(I_smooth);
title('Smoothed Image (3x3)');

subplot(1,3,3);
imshow(I_sharp);
title('Sharpened Image');
