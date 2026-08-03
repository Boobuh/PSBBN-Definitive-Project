#include <stdio.h>
#include <stdint.h>

int* FT_FontGeometryTable[3984];
int FontID1 = 197; // weak
int FontID2 = 394; // weak
int FontSize = 21; // weak

int FT_GetEMSquareSize2()
{
  int result; // $v0
  int v1; // $v1

  result = FontID1 * FontSize + FontID2;
  v1 = result + 0xFFFF;
  if ( result > -1 )
    v1 = FontID1 * FontSize + FontID2;
  FontSize = result - (v1 >> 16 << 16);
  return (unsigned int*)result;
}

int main (int argc, char* argv[])
{
	FILE* file;
	FILE* file2;
	char* filename;
	unsigned char* buffer;
	int error, i;
	unsigned long size, sizePST, timer, timerPST;
	char* outp;

	if (argc!=2)
	{
		fprintf (stderr, "PST FONT DECRYPT, usage: %s path-to-PST > path-to-output\n", argv[0]);
		exit(1);
	}
	filename=argv[1];
	for ( i = 0; i < 3973; ++i )
      		FT_FontGeometryTable[i] = FT_GetEMSquareSize2();
	file = fopen(filename, "rb");
	file2 = file;
	fseek(file2, 0, 2);
	size = ftell(file2);
	sizePST=size-1311;
	buffer=(char *)malloc(size*sizeof(char));
	fseek (file2, 1311, 0);
	error = fread(buffer, 1u, sizePST, file2);
	timer = 0;
	timerPST=1311;
	do
	{
		++timer;
        	outp = (char *)&FT_FontGeometryTable[timerPST % 0xF85];
		++timerPST;
        	*buffer ^= *outp;
        	printf("%c", *buffer);
        	*buffer++;
      	}
      	while ( timer < sizePST );
	fclose (file);
	return 0;
}
