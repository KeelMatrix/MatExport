function verifyMatlab(directory)
%VERIFYMATLAB Qualify the synthetic corpus on MATLAB R2026b for Windows x64.
assert(strcmp(version('-release'), '2026b'), 'Expected MATLAB R2026b.');
assert(strcmp(computer('arch'), 'win64'), 'Expected Windows x64.');
fprintf('MATLAB %s, %s\n', version, computer('arch'));
small = fullfile(directory, 'types.mat');
info = whos('-file', small);
disp(info);
assert(numel(info) == 2);
checkEntry(info, 'measurements', 'double', [3 5]);
checkEntry(info, 'Measurements', 'single', [3 5]);

data = load(small);
expectedDouble = [1 -2 3 -0.0 0 Inf -Inf NaN eps(0) 9.5 10.25 -11.5 -12.25 realmax 14.5];
expectedSingle = single([101 -102 103 -0.0 0 Inf -Inf NaN ...
    eps(single(0)) 109.5 110.25 -111.5 -112.25 realmax('single') 114.5]);
checkNumeric(data.measurements, expectedDouble);
checkNumeric(data.Measurements, expectedSingle);
fprintf('load and whos -file: both types, 3-by-5 shape, ordering, signed zero, NaN and infinities verified.\n');

large = fullfile(directory, 'over2gib.mat');
info = whos('-file', large);
disp(info);
assert(numel(info) == 1);
rows = 16;
columns = 2049 * 8192;
checkEntry(info, 'large', 'double', [rows columns]);
assert(dir(large).bytes > 2^31);
file = matfile(large);
for column = [1 8192 8193 2^24 2^24+1 2^24+2 columns]
    expected = ((column-1)*rows : column*rows-1).' + 0.25;
    assert(isequal(file.large(:, column), expected));
end
fprintf('matfile: selected columns verified across the block and 2 GiB boundaries.\n');

quickStart = load(fullfile(directory, 'samples.mat'));
assert(isequal(quickStart.samples, [1 3 5; 2 4 6]));
fprintf('load: package consumer quick start verified.\n');
end

function checkEntry(info, name, type, shape)
match = info(strcmp({info.name}, name));
assert(isscalar(match) && strcmp(match.class, type) && isequal(match.size, shape));
end

function checkNumeric(actual, expected)
assert(strcmp(class(actual), class(expected)) && isequal(size(actual), [3 5]));
assert(isequaln(actual(:), expected(:)));
assert(isinf(1 / actual(4)) && 1 / actual(4) < 0);
assert(isinf(1 / actual(5)) && 1 / actual(5) > 0);
end
