namespace KeelMatrix.MatExport;

/// <summary>Declares the name, final dimensions, and numeric type of one matrix.</summary>
public sealed class MatMatrixDefinition
{
    /// <summary>Creates a definition to be checked when opening a writer.</summary>
    /// <param name="name">A case-sensitive ASCII MATLAB variable name of at most 63 characters.</param>
    /// <param name="rows">The positive row count.</param>
    /// <param name="columns">The positive column count.</param>
    /// <param name="numericType">The exact type of all elements.</param>
    /// <exception cref="ArgumentNullException"><paramref name="name"/> is null.</exception>
    public MatMatrixDefinition(string name, int rows, int columns, MatNumericType numericType)
    {
        ArgumentNullException.ThrowIfNull(name);
        Name = name;
        Rows = rows;
        Columns = columns;
        NumericType = numericType;
    }

    /// <summary>Gets the variable name.</summary>
    public string Name { get; }

    /// <summary>Gets the declared row count.</summary>
    public int Rows { get; }

    /// <summary>Gets the declared column count.</summary>
    public int Columns { get; }

    /// <summary>Gets the declared element type.</summary>
    public MatNumericType NumericType { get; }
}

/// <summary>Specifies the exact binary numeric type of a matrix.</summary>
public enum MatNumericType
{
    /// <summary>64-bit IEEE 754 floating point, MATLAB double.</summary>
    Double = 0,

    /// <summary>32-bit IEEE 754 floating point, MATLAB single.</summary>
    Single = 1,
}
